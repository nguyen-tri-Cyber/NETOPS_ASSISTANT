"""Tests for gitignored .env fallback, gateway config precedence, and runner key isolation."""
from contextlib import asynccontextmanager
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from services.llm_gateway import main as gateway
from shared import config


def test_load_local_env_parses_comments_exports_and_quotes(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "\n"
        "GEMINI_API_KEY=placeholder-value-123\n"
        "export GEMINI_MODEL='gemini-3.5-flash-lite'\n"
        'ALLOWED_NETWORKS="127.0.0.1/32,::1/128"\n'
        "MALFORMED_LINE\n",
        encoding="utf-8",
    )
    parsed = config.load_local_env(env_file)
    assert parsed == {
        "GEMINI_API_KEY": "placeholder-value-123",
        "GEMINI_MODEL": "gemini-3.5-flash-lite",
        "ALLOWED_NETWORKS": "127.0.0.1/32,::1/128",
    }
    assert config.load_local_env(tmp_path / "missing.env") == {}


def test_gateway_settings_prefer_process_env_over_local_env(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("LLM_MODE", "gemini")

    fake_local = {"GEMINI_API_KEY": "from-dotenv", "GEMINI_MODEL": "model-from-dotenv"}
    with patch.object(gateway, "load_local_env", return_value=fake_local):
        assert gateway.provider_config() == {"Authorization": "Bearer from-dotenv"}

        monkeypatch.setenv("GEMINI_API_KEY", "from-terminal")
        assert gateway.provider_config() == {"Authorization": "Bearer from-terminal"}

        # Explicit empty value in environment must still fail rather than leaking .env.
        monkeypatch.setenv("GEMINI_API_KEY", "")
        with pytest.raises(gateway.HTTPException):
            gateway.provider_config()


def test_plan_accepts_tool_calls_with_stop_finish_reason(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")

    @asynccontextmanager
    async def provider(headers, messages, **options):
        yield httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "tool_calls": [{"function": {"name": "dns_lookup", "arguments": '{"host":"localhost"}'}}]
        }}]})

    with patch.object(gateway, "provider_response", provider):
        res = TestClient(gateway.app).post("/v1/plan", json={
            "question": "DNS localhost", "allowed_tools": ["dns_lookup"]
        })
    assert res.status_code == 200
    assert res.json()["calls"] == [{"name": "dns_lookup", "arguments": {"host": "localhost"}}]
