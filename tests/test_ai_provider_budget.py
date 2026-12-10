"""Provider accounting is exercised locally with a synthetic transport."""

import asyncio
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import httpx
import pytest

from services.llm_gateway import main as gateway
from services.llm_gateway import budget


@pytest.fixture
def llm_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-provider-key")
    monkeypatch.setenv("GEMINI_MODEL", "synthetic-model")
    monkeypatch.setenv("LLM_BUDGET_DB", str(tmp_path / "budget.sqlite3"))
    monkeypatch.setenv("LLM_PROVIDER_RATE_PER_MINUTE", "12")
    monkeypatch.setenv("LLM_PROVIDER_DAILY_BUDGET", "30")
    monkeypatch.setenv("LLM_PROVIDER_CONCURRENCY", "2")
    monkeypatch.setenv("LLM_PROVIDER_TIMEOUT_SECONDS", "2")


def install_transport(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(gateway.httpx, "AsyncClient", lambda **kwargs: original(
        **kwargs, transport=httpx.MockTransport(handler)))


@pytest.mark.parametrize(("setting", "code"), [
    ("LLM_PROVIDER_RATE_PER_MINUTE", "LLM_RATE_LIMIT"),
    ("LLM_PROVIDER_DAILY_BUDGET", "LLM_DAILY_BUDGET"),
])
def test_one_allowance_is_shared_between_model_routes(llm_env, gateway_client, monkeypatch, setting, code):
    monkeypatch.setenv(setting, "1")
    calls = []

    def reply(request):
        calls.append(request)
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": ""}}],
        })

    install_transport(monkeypatch, reply)
    plan = {"question": "Check a lab record", "allowed_tools": ["dns_lookup"]}
    assert gateway_client.post("/v1/plan", json=plan).status_code == 200
    denied = gateway_client.post("/v1/data-plan", json={
        "question": "List devices", "resources": ["devices"], "observed_at": "2026-12-09T00:00:00Z",
    })
    assert denied.status_code == 429
    assert denied.json()["detail"]["code"] == code
    assert int(denied.headers["retry-after"]) > 0
    answer = gateway_client.post("/v1/answer", json={"question": "Summarize", "results": []})
    assert f'"code":"{code}"' in answer.text
    assert len(calls) == 1


def test_retry_spends_the_same_budget(llm_env, gateway_client, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_DAILY_BUDGET", "1")
    calls = []

    def unavailable(request):
        calls.append(request)
        return httpx.Response(503)

    install_transport(monkeypatch, unavailable)
    response = gateway_client.post("/v1/plan", json={
        "question": "Check a lab record", "allowed_tools": ["dns_lookup"],
    })
    assert response.status_code == 429
    assert response.json()["detail"]["code"] == "LLM_DAILY_BUDGET"
    assert len(calls) == 1


def test_concurrent_reservations_persist_and_reset_at_utc_midnight(tmp_path, monkeypatch):
    now = [864000 - 20]
    monkeypatch.setattr(budget, "time", SimpleNamespace(time=lambda: now[0]))
    args = (tmp_path / "usage.sqlite3", 12, 3, 2, 2)

    def reserve():
        try:
            budget.ProviderBudget(*args).reserve_attempt()
            return "approved"
        except gateway.HTTPException as denied:
            return denied.detail["code"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: reserve(), range(8)))
    assert results.count("approved") == 3
    assert results.count("LLM_DAILY_BUDGET") == 5
    assert reserve() == "LLM_DAILY_BUDGET"
    now[0] += 20
    assert reserve() == "approved"


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_concurrency_is_released_after_timeout(llm_env, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_CONCURRENCY", "1")
    monkeypatch.setenv("LLM_PROVIDER_TIMEOUT_SECONDS", "1")
    receiving = asyncio.Event()
    calls = 0

    async def provider(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            receiving.set()
            await asyncio.Event().wait()
        return httpx.Response(200, json={})

    install_transport(monkeypatch, provider)

    @asynccontextmanager
    async def open_response():
        async with gateway.provider_response({}, [{"role": "user", "content": "Lab question"}]):
            yield

    async def read():
        async with open_response():
            return

    first = asyncio.create_task(read())
    await asyncio.wait_for(receiving.wait(), 2)
    try:
        with pytest.raises(gateway.HTTPException) as denied:
            async with open_response():
                pytest.fail("The active provider slot must be held")
        assert denied.value.status_code == 429
        assert denied.value.detail["code"] == "LLM_CONCURRENCY_LIMIT"
        with pytest.raises(TimeoutError):
            await first
        await read()
        assert calls == 2
    finally:
        if not first.done():
            first.cancel()
            await asyncio.gather(first, return_exceptions=True)
