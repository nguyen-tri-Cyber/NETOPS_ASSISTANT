"""Unit tests for real read_log security bounds and gateway cost/usage logging."""
from contextlib import asynccontextmanager
from dataclasses import replace
from unittest.mock import patch
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from services.llm_gateway import main as gateway
from services.mcp_tools.config import Settings
from services.mcp_tools.tools import read_log_impl
from shared.tool_catalog import validate_tool_call


@pytest.mark.anyio
async def test_read_log_reads_bounded_and_redacts_secrets(tmp_path):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    fake_secret = "AIza" + "0123456789abcdefghij0123456789ABCDE"
    fake_aq = "AQ." + "Ab8RN6MockTestTokenValue1234567890"
    (log_dir / "demo.log").write_text(
        f"line1 GEMINI_API_KEY={fake_secret}\n"
        f"line2 token={fake_aq}\n"
        "line3 normal ok\n"
        "line4 trailing\n",
        encoding="utf-8",
    )
    cfg = replace(Settings.from_env(), log_dir=log_dir, max_log_bytes=200, max_log_lines=10)
    res = await read_log_impl("demo", max_lines=2, settings=cfg)
    assert res["log_id"] == "demo"
    assert res["line_count"] == 2
    assert res["truncated"] is True
    joined = "\n".join(res["lines"])
    assert fake_secret not in joined
    assert fake_aq not in joined
    assert "[REDACTED]" in joined


@pytest.mark.anyio
@pytest.mark.parametrize("bad_id", ["../.env", "..\\secrets", "a/b", "missing_id", "demo.log", ""])
async def test_read_log_blocks_traversal_and_invalid_ids(tmp_path, bad_id):
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    (tmp_path / ".env").write_text("SECRET=nope\n", encoding="utf-8")
    cfg = replace(Settings.from_env(), log_dir=log_dir)
    with pytest.raises(ValueError):
        await read_log_impl(bad_id, max_lines=10, settings=cfg)


def test_validate_tool_call_accepts_read_log_and_rejects_traversal():
    validate_tool_call("read_log", {"log_id": "sample", "max_lines": 10})
    for bad in ({"log_id": "../.env"}, {"log_id": "sample", "max_lines": True}, {"log_id": "sample", "extra": 1}):
        with pytest.raises(ValueError):
            validate_tool_call("read_log", bad)


def test_gateway_cost_calculation_and_plan_usage_logging(monkeypatch, caplog):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("LLM_INPUT_COST_PER_1M_USD", "0.10")
    monkeypatch.setenv("LLM_OUTPUT_COST_PER_1M_USD", "0.40")

    @asynccontextmanager
    async def provider(headers, messages, **options):
        if options.get("stream"):
            yield httpx.Response(200, text=(
                'data: {"choices":[{"delta":{"content":"OK"},"finish_reason":"stop"}]}\n\n'
                'data: {"choices":[],"usage":{"prompt_tokens":1000,"completion_tokens":500}}\n\n'
                'data: [DONE]\n\n'))
        else:
            yield httpx.Response(200, json={
                "choices": [{"finish_reason": "tool_calls", "message": {
                    "tool_calls": [{"function": {"name": "read_log", "arguments": '{"log_id":"sample"}'}}]
                }}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 50},
            })

    with patch.object(gateway, "provider_response", provider):
        plan_res = TestClient(gateway.app).post("/v1/plan", json={
            "question": "Tóm tắt log", "allowed_tools": ["read_log"]})
        assert plan_res.status_code == 200
        assert plan_res.json()["calls"] == [{"name": "read_log", "arguments": {"log_id": "sample"}}]

        ans_res = TestClient(gateway.app).post("/v1/answer", json={"question": "Tóm tắt log", "results": []})
        # 1000 * 0.10 / 1e6 + 500 * 0.40 / 1e6 = 0.0001 + 0.0002 = 0.0003
        assert '"cost_usd":0.0003' in ans_res.text
        assert '"input_tokens":1000' in ans_res.text
