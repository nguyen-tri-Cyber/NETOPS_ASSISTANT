"""Integration tests for MCPServer tool registration, JSON-RPC calls, and Streamable HTTP."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from services.mcp_tools.config import Settings, parse_allowed_networks
from services.mcp_tools.server import create_mcp_server


def _test_settings() -> Settings:
    return Settings(
        transport="streamable-http",
        host="127.0.0.1",
        port=8000,
        streamable_http_path="/mcp",
        allowed_networks=parse_allowed_networks("127.0.0.0/8,192.168.0.0/16,::1/128"),
        ping_timeout_sec=5.0,
        port_check_timeout_sec=1.0,
        dns_timeout_sec=2.0,
        log_level="WARNING",
    )


@pytest.mark.anyio
async def test_mcp_lists_four_network_tools() -> None:
    mcp = create_mcp_server(_test_settings())
    tools = await mcp.list_tools()
    names = {t.name for t in tools}
    assert names == {"ping_host", "dns_lookup", "check_port", "read_log"}


@pytest.mark.anyio
async def test_mcp_call_tool_check_port_and_security_block() -> None:
    mcp = create_mcp_server(_test_settings())

    async def _noop(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(_noop, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]

    try:
        result = await mcp.call_tool("check_port", {"host": "127.0.0.1", "port": port})
        payload = (
            result.structuredContent
            if getattr(result, "structuredContent", None)
            else json.loads(result.content[0].text)
        )
        assert payload["ok"] is True
        assert payload["simulated"] is False
        assert payload["data"]["open"] is True
        assert payload["data"]["port"] == port
    finally:
        server.close()
        await server.wait_closed()

    # Calling ping_host on disallowed IP must fail
    result = await mcp.call_tool("ping_host", {"host": "8.8.8.8"})
    assert result.is_error is True
    assert result.structured_content["ok"] is False
    assert result.structured_content["simulated"] is False


@pytest.mark.anyio
async def test_streamable_http_endpoint_initialize_and_tools_list() -> None:
    mcp = create_mcp_server(_test_settings())
    app = mcp.streamable_http_app(stateless_http=True, json_response=True)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            init_req = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest-client", "version": "1.0.0"},
                },
            }
            headers = {
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            }
            init_resp = await client.post("/mcp", json=init_req, headers=headers)
            assert init_resp.status_code == 200
            assert init_resp.json()["result"]["serverInfo"]["name"] == "uth-net-tools"

            list_req = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
            list_resp = await client.post("/mcp", json=list_req, headers=headers)
            assert list_resp.status_code == 200
            tool_names = {t["name"] for t in list_resp.json()["result"]["tools"]}
            assert tool_names == {"ping_host", "dns_lookup", "check_port", "read_log"}
