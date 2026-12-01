"""Unit tests for ping_host, dns_lookup, and check_port implementations."""

from __future__ import annotations

import asyncio
import subprocess
from unittest.mock import patch

import pytest

from services.mcp_tools.config import Settings, parse_allowed_networks
from services.mcp_tools.tools import _ping_reachable, check_port_impl, dns_lookup_impl, ping_host_impl


@pytest.mark.parametrize("ip,output,expected", [
    ("127.0.0.1", "Reply from 127.0.0.1: bytes=32 time<1ms TTL=128", True),
    ("192.168.50.20", "Reply from 192.168.50.1: Destination host unreachable.", False),
    ("::1", "Reply from ::1: time<1ms", True),
    ("::1", "Destination host unreachable.", False),
])
def test_windows_ping_needs_echo_reply_even_when_exit_zero(ip, output, expected):
    with patch("services.mcp_tools.tools.platform.system", return_value="Windows"):
        proc = subprocess.CompletedProcess(["ping"], 0, output, "")
        assert _ping_reachable(proc, ip) is expected


def _test_settings() -> Settings:
    return Settings(
        transport="stdio",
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
async def test_ping_host_success() -> None:
    cfg = _test_settings()
    fake_proc = subprocess.CompletedProcess(
        args=["ping"], returncode=0, stdout="Reply from 127.0.0.1: bytes=32 time<1ms TTL=128", stderr=""
    )
    with patch("services.mcp_tools.tools._run_ping_subprocess", return_value=fake_proc) as mock_ping:
        res = await ping_host_impl("127.0.0.1", count=4, settings=cfg)

    mock_ping.assert_called_once()
    assert mock_ping.call_args.args[1] == 4
    assert res["reachable"] is True
    assert res["resolved_ip"] == "127.0.0.1"


@pytest.mark.anyio
async def test_ping_host_rejects_disallowed_ip() -> None:
    cfg = _test_settings()
    with pytest.raises(ValueError, match="ngoài dải mạng được phép"):
        await ping_host_impl("8.8.8.8", count=1, settings=cfg)


@pytest.mark.anyio
async def test_dns_lookup_localhost() -> None:
    cfg = _test_settings()
    res = await dns_lookup_impl("localhost", settings=cfg)
    assert res["name"] == "localhost"
    assert len(res["addresses"]) >= 1
    assert "127.0.0.1" in res["ipv4"] or "::1" in res["ipv6"]


@pytest.mark.anyio
async def test_check_port_open_and_closed() -> None:
    cfg = _test_settings()

    async def _noop(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(_noop, "127.0.0.1", 0)
    open_port = server.sockets[0].getsockname()[1]

    try:
        open_res = await check_port_impl("127.0.0.1", open_port, timeout_sec=1.0, settings=cfg)
        assert open_res["status"] == "open"
        assert open_res["port"] == open_port
    finally:
        server.close()
        await server.wait_closed()

    # Now port is closed
    closed_res = await check_port_impl("127.0.0.1", open_port, timeout_sec=0.5, settings=cfg)
    # Some Windows/firewall stacks silently drop SYNs to a closed socket.
    assert closed_res["status"] in {"closed", "timeout"}
