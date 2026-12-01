"""Real loopback MCP transport; no Gemini and no external network targets."""
import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from services.agent.mcp_client import execute_real_mcp_tool
from shared.contracts import ToolCall


def test_sdk_http_real_tools_and_agent_adapter():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "services.mcp_tools.http_app:app",
                             "--host", "127.0.0.1", "--port", str(port)],
                            cwd=Path(__file__).resolve().parents[1],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with httpx.Client(trust_env=False, timeout=0.5) as client:
            deadline = time.monotonic() + 15
            while True:
                try:
                    client.get(base + "/health").raise_for_status()
                    break
                except httpx.HTTPError:
                    if time.monotonic() >= deadline or proc.poll() is not None:
                        raise RuntimeError("MCP failed to start")
                    time.sleep(0.1)

        async def verify():
            async with streamable_http_client(base + "/mcp") as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    assert {t.name for t in (await session.list_tools()).tools} == {
                        "ping_host", "dns_lookup", "check_port", "read_log"}
                    for name, arguments in [
                        ("dns_lookup", {"host": "localhost"}),
                        ("check_port", {"host": "127.0.0.1", "port": port}),
                        ("ping_host", {"host": "127.0.0.1", "count": 1}),
                        ("read_log", {"log_id": "sample", "max_lines": 3}),
                    ]:
                        result = (await session.call_tool(name, arguments)).structured_content
                        assert result["ok"] and not result["simulated"], result
                        if name == "ping_host":
                            assert result["data"]["reachable"], result
                        if name == "check_port":
                            assert result["data"]["open"], result
                        if name == "read_log":
                            assert result["data"]["line_count"] >= 1, result
                    rejected = await session.call_tool("ping_host", {"host": "203.0.113.1"})
                    assert rejected.is_error and not rejected.structured_content["simulated"]
                    rejected_log = await session.call_tool("read_log", {"log_id": "../.env"})
                    assert rejected_log.is_error
            from unittest.mock import patch
            with patch.dict(os.environ, {"MCP_SERVER_URL": base + "/mcp"}):
                result = await execute_real_mcp_tool(None, "live", ToolCall(
                    name="check_port", arguments={"host": "127.0.0.1", "port": port}))
                assert result.ok and result.data["open"] and not result.simulated

        asyncio.run(verify())

        # Exercise the real orchestration path end to end. Only Gemini is replaced
        # with deterministic provider frames; MCP still uses the actual TCP server.
        from contextlib import asynccontextmanager
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from services.frontend import main as frontend
        from services.agent import main as agent
        from services.llm_gateway import main as gateway
        from services.agent import llm_client

        @asynccontextmanager
        async def provider(headers, messages, **options):
            if options.get("stream"):
                assert '"simulated":false' in messages[-1]["content"]
                assert '"open":true' in messages[-1]["content"]
                yield httpx.Response(200, text=(
                    'data: {"choices":[{"delta":{"content":"TCP lab open"},"finish_reason":"stop"}]}\n\n'
                    'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":3}}\n\n'
                    'data: [DONE]\n\n'))
            else:
                import json
                yield httpx.Response(200, json={"choices": [{"finish_reason": "tool_calls", "message": {
                    "tool_calls": [{"function": {"name": "check_port", "arguments": json.dumps({
                        "host": "127.0.0.1", "port": port})}}]}}]})

        apps = {"agent": agent.app, "llm": gateway.app}

        class Routing(httpx.AsyncBaseTransport):
            async def handle_async_request(self, request):
                return await httpx.ASGITransport(app=apps[request.url.host]).handle_async_request(request)

        original_client = httpx.AsyncClient
        with (
            patch.dict(os.environ, {"LLM_MODE": "gemini", "GEMINI_API_KEY": "test-placeholder",
                                    "GEMINI_MODEL": "test-model", "MCP_SERVER_URL": base + "/mcp"}),
            patch.object(frontend, "MODE", "real"), patch.object(agent, "MODE", "real"),
            patch.object(frontend, "AGENT_URL", "http://agent"),
            patch.object(llm_client, "LLM_BASE_URL", "http://llm"),
            patch.object(gateway, "provider_response", provider),
            patch.object(httpx, "AsyncClient", lambda **kw: original_client(**kw, transport=Routing())),
        ):
            response = TestClient(frontend.app).post("/api/v1/chat", json={"question": "TCP lab"})
        assert response.status_code == 200
        assert '"simulated":false' in response.text
        assert '"open":true' in response.text
        assert "TCP lab open" in response.text
        assert '"input_tokens":10' in response.text
        assert '"status":"ok"' in response.text
        assert "event: error" not in response.text
    finally:
        proc.terminate()
        proc.wait(timeout=10)
