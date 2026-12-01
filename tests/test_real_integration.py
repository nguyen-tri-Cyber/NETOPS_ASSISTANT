"""Adapter tests use a fake provider; these do not certify live Gemini."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from services.agent.tool_handler import ToolValidationError, validate_tool_plan
from services.llm_gateway import main as gateway
from shared.contracts import ToolCall


def test_agent_rejects_parameters_before_execution():
    for args in ({"host": "localhost", "port": True},
                 {"host": "localhost", "port": 80.0},
                 {"host": "localhost", "port": 70000},
                 {"host": "localhost;whoami", "port": 80},
                 {"host": "localhost", "port": 80, "shell": "x"}):
        with pytest.raises(ToolValidationError):
            validate_tool_plan([ToolCall(name="check_port", arguments=args)], real=True)


def test_real_plan_uses_lab_arguments_not_fixture(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    from contextlib import asynccontextmanager
    import httpx

    @asynccontextmanager
    async def provider(headers, messages, **options):
        assert {t["function"]["name"] for t in options["tools"]} == {"check_port"}
        yield httpx.Response(200, json={"choices": [{"finish_reason": "tool_calls", "message": {
            "tool_calls": [{"function": {"name": "check_port", "arguments":
                '{"host":"127.0.0.1","port":8002}'}}]}}]})

    with patch.object(gateway, "provider_response", provider):
        response = TestClient(gateway.app).post("/v1/plan", json={
            "question": "Check port 8002 on 127.0.0.1", "allowed_tools": ["check_port"]})
    assert response.status_code == 200
    assert response.json()["calls"][0]["arguments"] == {"host": "127.0.0.1", "port": 8002}


def test_gateway_stream_failure_has_error_event(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def broken(*args, **kwargs):
        raise gateway.ProviderError("offline")
        yield

    with patch.object(gateway, "provider_response", broken):
        response = TestClient(gateway.app).post("/v1/answer", json={"question": "DNS", "results": []})
    assert "event: error" in response.text
    assert '"status":"error"' in response.text
    assert "event: delta" not in response.text


def test_real_agent_refuses_mock_gateway(monkeypatch):
    import httpx
    from services.agent import main as agent
    monkeypatch.setattr(agent, "MODE", "real")
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(**kw,
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"mode": "mock"}))))
    response = TestClient(agent.app).post("/api/v1/chat", json={"question": "DNS localhost"})
    assert "REAL_REQUIRES_GEMINI" in response.text
    assert '"status":"error"' in response.text
    assert "event: tool_result" not in response.text


def test_real_agent_reports_llm_connection_error_when_gateway_down(monkeypatch):
    import httpx
    from services.agent import main as agent
    monkeypatch.setattr(agent, "MODE", "real")

    def broken_handler(request):
        raise httpx.ConnectError("Connection refused", request=request)

    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(**kw,
        transport=httpx.MockTransport(broken_handler)))
    response = TestClient(agent.app).post("/api/v1/chat", json={"question": "Ping 127.0.0.1"})
    assert "LLM_CONNECTION_ERROR" in response.text
    assert "INTERNAL_ERROR" not in response.text
    assert '"status":"error"' in response.text
