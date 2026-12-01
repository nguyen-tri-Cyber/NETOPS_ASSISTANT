"""Tests for Lab 7.1 console LLM client, SSE TTFT timing, and 429/503/401 retry behavior."""
import httpx
import pytest

from labs.lab7_1.fault_server import FaultServerState, start_fault_server
from labs.lab7_1.llm_cli import estimate_cost_usd, resolve_api_key, run_chat_call


def test_resolve_api_key_prefers_env_and_never_hardcodes(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-llm-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    assert resolve_api_key(use_dotenv=False) == "test-llm-key"
    monkeypatch.delenv("LLM_API_KEY")
    assert resolve_api_key(use_dotenv=False) == "test-gemini-key"
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(RuntimeError):
        resolve_api_key(use_dotenv=False)


def test_estimate_cost_usd_returns_null_without_rates():
    assert estimate_cost_usd(100, 50) is None
    assert estimate_cost_usd(1000, 500, 0.10, 0.40) == 0.0003


def test_retry_with_backoff_jitter_and_retry_after():
    state = FaultServerState(sequence=[429, 503], retry_after="0.08", seed=123)
    srv, _ = start_fault_server(state)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        metrics = run_chat_call(
            url=url,
            api_key="test-key",
            model="mock-model",
            question="test stream",
            stream=True,
            max_retries=3,
            base_delay=0.02,
            jitter_max=0.02,
            input_cost_per_1m=0.10,
            output_cost_per_1m=0.40,
            seed=123,
        )
        assert metrics.attempts == 3
        assert len(metrics.retries) == 2
        assert metrics.retries[0].status_code == 429
        assert metrics.retries[0].wait_sec >= 0.08  # honored Retry-After
        assert metrics.retries[1].status_code == 503
        assert metrics.ttft_ms is not None and metrics.ttft_ms <= metrics.total_ms
        assert metrics.input_tokens == 24 and metrics.output_tokens == 8
        assert metrics.cost_usd == 0.0000056
    finally:
        srv.shutdown()
        srv.server_close()


def test_non_retryable_401_stops_immediately():
    state = FaultServerState(sequence=[401, 200])
    srv, _ = start_fault_server(state)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            run_chat_call(
                url=url,
                api_key="bad-key",
                model="mock-model",
                question="auth check",
                stream=False,
                max_retries=3,
                base_delay=0.01,
            )
        assert exc_info.value.response.status_code == 401
        assert len(state.requests) == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_timeout_triggers_retry_and_recovers():
    state = FaultServerState(sequence=["timeout"], timeout_sleep=0.25)
    srv, _ = start_fault_server(state)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        metrics = run_chat_call(
            url=url,
            api_key="test-key",
            model="mock-model",
            question="timeout test",
            stream=False,
            max_retries=2,
            base_delay=0.01,
            jitter_max=0.01,
            timeout_sec=0.08,
            seed=1,
        )
        assert metrics.attempts == 2
        assert metrics.retries[0].status_code is None
        assert metrics.text == "Simulated OK after retry"
    finally:
        srv.shutdown()
        srv.server_close()


def test_partial_stream_drop_never_replays():
    state = FaultServerState(sequence=["partial_drop", 200])
    srv, _ = start_fault_server(state)
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        try:
            metrics = run_chat_call(
                url=url,
                api_key="test-key",
                model="mock-model",
                question="drop test",
                stream=True,
                max_retries=3,
                base_delay=0.01,
            )
            assert metrics.output_tokens is None
        except Exception:
            pass
        assert len(state.requests) == 1
    finally:
        srv.shutdown()
        srv.server_close()
