"""Finite retry, timeout and stream accounting against an HTTP mock transport."""
import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from services.llm_gateway import main as gateway


@pytest.fixture
def provider_env(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(gateway.asyncio, "sleep", AsyncMock())


@pytest.mark.parametrize("failure", [503, 429, "timeout"])
def test_finite_retry_and_timeout(provider_env, monkeypatch, failure, gateway_client):
    calls = []
    original = httpx.AsyncClient

    def respond(request):
        calls.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("mock timeout", request=request)
        return httpx.Response(failure)

    monkeypatch.setattr(gateway.httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(respond)))
    response = gateway_client.post("/v1/plan", json={
        "question": "DNS localhost", "allowed_tools": ["dns_lookup"]})
    assert response.status_code == 502
    assert len(calls) == 3


def test_usage_and_token_cap(provider_env, monkeypatch, gateway_client):
    monkeypatch.setenv("LLM_MAX_TOKENS", "99999")
    original = httpx.AsyncClient

    def respond(request):
        payload = json.loads(request.content)
        assert payload["max_tokens"] == 4096
        assert payload["stream_options"]["include_usage"]
        return httpx.Response(200, text=(
            'data: {"choices":[{"delta":{"content":"Measured"},"finish_reason":null}]}\n\n'
            'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n'
            'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":2}}\n\n'
            'data: [DONE]\n\n'))

    monkeypatch.setattr(gateway.httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(respond)))
    response = gateway_client.post("/v1/answer", json={"question": "DNS", "results": []})
    assert '"input_tokens":10' in response.text
    assert '"output_tokens":2' in response.text
    assert '"simulated":false' in response.text
    assert '"status":"ok"' in response.text


def test_answer_redacts_credentials_before_leaving_gateway(provider_env, monkeypatch, gateway_client):
    original = httpx.AsyncClient
    submitted = []

    def respond(request):
        submitted.extend(json.loads(request.content)["messages"])
        return httpx.Response(200, text='data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n')

    monkeypatch.setattr(gateway.httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(respond)))
    response = gateway_client.post("/v1/answer", json={
        "question": "Diagnose DNS. test-placeholder",
        "messages": [{"role": "user", "content": "Bearer synthetic-history-credential"}],
        "results": [],
    })
    assert '"status":"ok"' in response.text
    assert submitted[1]["content"] == "Bearer [REDACTED]"
    assert json.loads(submitted[2]["content"])["question"] == "Diagnose DNS. [REDACTED]"


def test_never_replays_partial_stream(provider_env, monkeypatch, gateway_client):
    original = httpx.AsyncClient
    calls = []

    class Interrupted(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
            raise httpx.ReadError("mock interrupted")

    def respond(request):
        calls.append(request)
        return httpx.Response(200, stream=Interrupted())

    monkeypatch.setattr(gateway.httpx, "AsyncClient", lambda **kw: original(
        **kw, transport=httpx.MockTransport(respond)))
    response = gateway_client.post("/v1/answer", json={"question": "DNS", "results": []})
    assert response.text.count("partial") == 1
    assert '"status":"error"' in response.text and "event: error" in response.text
    assert len(calls) == 1
