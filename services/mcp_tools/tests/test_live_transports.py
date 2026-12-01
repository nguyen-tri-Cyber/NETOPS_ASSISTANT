"""Exercise real child-process HTTP and stdio transports using the official client."""

import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client


ROOT = Path(__file__).resolve().parents[3]


async def exercise(read, write):
    async with ClientSession(read, write, read_timeout_seconds=10) as client:
        await client.initialize()
        listed = await client.list_tools()
        assert {t.name for t in listed.tools} == {"ping_host", "dns_lookup", "check_port", "read_log"}
        ping_schema = next(t for t in listed.tools if t.name == "ping_host").input_schema
        assert ping_schema["properties"]["count"]["maximum"] == 4

        result = await client.call_tool("dns_lookup", {"host": "localhost"})
        assert not result.is_error
        assert result.structured_content["simulated"] is False
        assert "127.0.0.1" in result.structured_content["data"]["addresses"]
        assert result.structured_content["data"]["host"] == "localhost"

        result = await client.call_tool("ping_host", {"host": "127.0.0.1", "count": 1})
        assert not result.is_error
        assert result.structured_content["data"]["reachable"] is True

        async def close_connection(reader, writer):
            writer.close()
            await writer.wait_closed()

        listener = await asyncio.start_server(close_connection, "127.0.0.1", 0)
        port = listener.sockets[0].getsockname()[1]
        try:
            result = await client.call_tool("check_port", {"host": "127.0.0.1", "port": port})
            assert not result.is_error
            assert result.structured_content["data"]["open"] is True
        finally:
            listener.close()
            await listener.wait_closed()
        result = await client.call_tool("check_port", {"host": "127.0.0.1", "port": port})
        assert not result.is_error
        assert result.structured_content["data"]["open"] is False

        result = await client.call_tool("read_log", {"log_id": "sample", "max_lines": 5})
        assert not result.is_error
        assert result.structured_content["simulated"] is False
        assert result.structured_content["data"]["line_count"] >= 1

        for tool, args in [
            ("ping_host", {"host": "8.8.8.8"}),
            ("ping_host", {"host": "127.0.0.1; whoami"}),
            ("ping_host", {"host": "127.0.0.1", "count": True}),
            ("check_port", {"host": "127.0.0.1", "port": 70000}),
            ("read_log", {"log_id": "../.env"}),
        ]:
            assert (await client.call_tool(tool, args)).is_error


@pytest.mark.anyio
async def test_real_stdio_transport():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "services.mcp_tools.server", "--transport", "stdio"],
        cwd=str(ROOT),
        env={**os.environ, "ALLOWED_NETWORKS": "127.0.0.1/32,::1/128"},
    )
    async with stdio_client(params) as (read, write):
        await exercise(read, write)


@pytest.mark.anyio
async def test_real_http_transport_custom_path(tmp_path):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    log_path = tmp_path / "server.log"
    with log_path.open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            [sys.executable, "-m", "services.mcp_tools.server", "--transport", "streamable-http",
             "--host", "127.0.0.1", "--port", str(port), "--path", "/lab-mcp"],
            cwd=ROOT, stdout=log, stderr=log,
            env={**os.environ, "ALLOWED_NETWORKS": "127.0.0.1/32,::1/128"},
        )
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    pytest.fail(log_path.read_text(encoding="utf-8"))
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", port)
                    writer.close()
                    await writer.wait_closed()
                    break
                except OSError:
                    await asyncio.sleep(0.05)
            else:
                pytest.fail("HTTP server did not start within 5 seconds")
            async with streamable_http_client(f"http://127.0.0.1:{port}/lab-mcp") as (read, write):
                await exercise(read, write)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
