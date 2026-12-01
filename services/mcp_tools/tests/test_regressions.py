"""Regression checks for configuration, network boundaries and MCP inputs."""

import asyncio
import socket
import time
from dataclasses import replace
from unittest.mock import patch

import pytest

from services.mcp_tools.config import Settings, parse_allowed_networks
from services.mcp_tools.server import create_mcp_server
from services.mcp_tools.tools import check_port_impl, dns_lookup_impl, ping_host_impl


def test_default_scope_is_loopback_only(monkeypatch):
    monkeypatch.delenv("ALLOWED_NETWORKS", raising=False)
    cfg = Settings.from_env()
    assert all(net.is_loopback for net in cfg.allowed_networks)


@pytest.mark.parametrize("raw", ["", " ", ","])
def test_explicit_empty_scope_is_rejected(raw):
    with pytest.raises(ValueError):
        parse_allowed_networks(raw)


@pytest.mark.parametrize("field,value", [
    ("dns_timeout_sec", float("nan")), ("dns_timeout_sec", 0),
    ("ping_timeout_sec", float("inf")), ("port_check_timeout_sec", -1),
    ("port", 70000), ("transport", "sse"), ("streamable_http_path", "mcp"),
])
def test_invalid_settings_fail_at_startup(field, value):
    with pytest.raises(ValueError):
        replace(Settings.from_env(), **{field: value})


@pytest.mark.anyio
@pytest.mark.parametrize("count", [0, 5, -1, True, 1.5, "2"])
async def test_bad_count_never_runs_ping(count):
    with patch("services.mcp_tools.tools._run_ping_subprocess") as ping:
        with pytest.raises(ValueError):
            await ping_host_impl("127.0.0.1", count, Settings.from_env())
    ping.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize("timeout", [0, -1, 6, float("nan"), float("inf"), True, "2"])
async def test_bad_tcp_timeout_never_connects(timeout):
    with patch("services.mcp_tools.tools.asyncio.open_connection") as connect:
        with pytest.raises(ValueError):
            await check_port_impl("127.0.0.1", 80, timeout, Settings.from_env())
    connect.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize("tool", ["ping", "tcp"])
async def test_resolution_has_deadline_without_blocking_event_loop(tool):
    cfg = replace(Settings.from_env(), dns_timeout_sec=0.03)

    def slow_resolve(*args, **kwargs):
        time.sleep(0.2)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]

    ticks = []

    async def heartbeat():
        await asyncio.sleep(0.01)
        ticks.append(time.perf_counter())

    started = time.perf_counter()
    with patch("services.mcp_tools.security.socket.getaddrinfo", side_effect=slow_resolve):
        beat = asyncio.create_task(heartbeat())
        with pytest.raises(ValueError, match="thời gian chờ"):
            if tool == "ping":
                await ping_host_impl("lab.example", 1, cfg)
            else:
                await check_port_impl("lab.example", 80, None, cfg)
        elapsed = time.perf_counter() - started
        await beat
    assert elapsed < 0.15
    assert ticks[0] - started < 0.15


@pytest.mark.anyio
async def test_dns_rejects_mixed_allowed_and_external_answers():
    answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))
               for ip in ("127.0.0.1", "8.8.8.8")]
    with patch("socket.getaddrinfo", return_value=answers):
        with pytest.raises(ValueError, match="ngoài dải mạng"):
            await dns_lookup_impl("lab.example", Settings.from_env())


@pytest.mark.anyio
async def test_mcp_dns_scope_across_config_wrapper_and_resolver():
    cfg = replace(Settings.from_env(), allowed_networks=parse_allowed_networks("127.0.0.1/32"))
    mcp = create_mcp_server(cfg)
    answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))
               for ip in ("127.0.0.1", "8.8.8.8")]
    with patch("socket.getaddrinfo", return_value=answers):
        result = await mcp.call_tool("dns_lookup", {"host": "lab.example"})
    assert result.is_error
    assert result.structured_content["ok"] is False
    assert "ngoài dải mạng" in result.structured_content["error"]


@pytest.mark.anyio
@pytest.mark.parametrize("tool,args", [
    ("ping_host", {"host": "127.0.0.1", "count": True}),
    ("ping_host", {"host": "127.0.0.1", "count": "2"}),
    ("check_port", {"host": "127.0.0.1", "port": True}),
    ("check_port", {"host": "127.0.0.1", "port": "80"}),
    ("check_port", {"host": "127.0.0.1", "port": 80, "timeout_sec": "2"}),
])
async def test_mcp_schema_rejects_coercion(tool, args):
    mcp = create_mcp_server()
    with patch("services.mcp_tools.server.ping_host_impl") as ping, \
         patch("services.mcp_tools.server.check_port_impl") as tcp:
        with pytest.raises(Exception):
            await mcp.call_tool(tool, args)
    ping.assert_not_called()
    tcp.assert_not_called()


@pytest.mark.anyio
async def test_mcp_tcp_default_uses_configured_timeout():
    cfg = replace(Settings.from_env(), port_check_timeout_sec=0.7)
    mcp = create_mcp_server(cfg)
    with patch("services.mcp_tools.server.check_port_impl", return_value={"status": "open"}) as tcp:
        await mcp.call_tool("check_port", {"host": "127.0.0.1", "port": 80})
    assert tcp.call_args.kwargs["timeout_sec"] is None
