"""Real loopback MCP transport; no Gemini and no external network targets."""
import asyncio
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from services.agent.mcp_client import execute_real_mcp_tool
from shared.contracts import ToolCall


def test_sdk_http_real_tools_and_agent_adapter(monkeypatch):
    token = "isolated-tools-test"
    monkeypatch.setenv("NETOPS_TOOLS_TOKEN", token)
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

            assert client.post(base + "/mcp", json={}).status_code == 401

        async def verify_tools(transport):
            async with streamable_http_client(base + "/mcp", http_client=transport) as streams:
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
        async def verify():
            async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, trust_env=False) as transport:
                await verify_tools(transport)
            monkeypatch.setenv("MCP_SERVER_URL", base + "/mcp")
            result = await execute_real_mcp_tool(None, "live", ToolCall(
                name="check_port", arguments={"host": "127.0.0.1", "port": port}))
            assert result.ok and result.data["open"] and not result.simulated

        asyncio.run(verify())

    finally:
        proc.terminate()
        proc.wait(timeout=10)
