"""MCP Server entrypoint supporting Streamable HTTP (default) and stdio transports."""

from __future__ import annotations

import argparse
from collections.abc import Awaitable
from dataclasses import replace
import json
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field
from mcp.types import CallToolResult, TextContent
from shared.contracts import ToolResult
from shared.tool_errors import ERRORS, DNS_REASONS, error_data
from shared.timestamps import utc_iso
from datetime import datetime, timezone

from services.mcp_tools.config import Settings
from services.mcp_tools.security import configure_audit_logger
from services.mcp_tools.tools import check_port_impl, dns_lookup_impl, ping_host_impl, read_log_impl


async def _contract_result(name: str, operation: Awaitable[dict[str, Any]]) -> CallToolResult:
    """Map real tool data to the existing G3/G4 ToolResult contract."""
    try:
        data = await operation
        if name == "dns_lookup":
            data["host"] = data.pop("name")
        elif name == "check_port":
            data["open"] = data["status"] == "open"
        failed = name == "ping_host" and data.get("returncode") == -1
        if failed:
            data.update(error_data('ICMP_TIMEOUT'))
        result = ToolResult(name=name, ok=not failed, simulated=False, data=data,
                            error="Ping quá thời gian chờ." if failed else None)
    except ValueError as exc:
        code = getattr(exc, 'code', 'INVALID_ARGUMENTS')
        result = ToolResult(name=name, ok=False, simulated=False,
                            data=error_data(code), error=ERRORS.get(code, ERRORS['TOOL_FAILED'])[1])
        if getattr(exc, 'dns_reason', None) in DNS_REASONS:
            result.data['dns_reason'] = exc.dns_reason
    except OSError:
        result = ToolResult(name=name, ok=False, simulated=False,
                            data=error_data('TOOL_EXECUTION_FAILED'), error=ERRORS['TOOL_EXECUTION_FAILED'][1])
    result.data.update(measured_at=utc_iso(datetime.now(timezone.utc)), source='mcp_tools')
    payload = result.model_dump()
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
        structured_content=payload, is_error=not result.ok,
    )


def create_mcp_server(settings: Settings | None = None) -> MCPServer:
    """Create and configure the NetOps MCPServer instance with 3 network tools."""
    cfg = settings or Settings.from_env()
    configure_audit_logger(cfg.log_level)

    mcp = MCPServer(
        name="uth-net-tools",
        instructions=(
            "MCP Server cung cấp 3 công cụ kiểm tra mạng nội bộ (ping_host, dns_lookup, check_port). "
            "Chỉ kiểm tra các thiết bị nằm trong dải mạng được cấp phép."
        ),
        log_level=cfg.log_level,  # type: ignore[arg-type]
    )

    @mcp.tool()
    async def ping_host(
        host: Annotated[str, Field(strict=True, min_length=1, max_length=253)],
        count: Annotated[int, Field(strict=True, ge=1, le=4)] = 2,
    ) -> CallToolResult:
        """Kiểm tra một máy trong mạng nội bộ được phép có phản hồi ICMP ping không.

        Args:
            host: Địa chỉ IP hoặc tên miền nội bộ (ví dụ: 127.0.0.1, 192.168.1.1).
            count: Số gói tin ping gửi đi (từ 1 đến 4, mặc định 2).
        """
        return await _contract_result("ping_host", ping_host_impl(host=host, count=count, settings=cfg))

    @mcp.tool()
    async def dns_lookup(host: Annotated[str, Field(strict=True, min_length=1, max_length=253)]) -> CallToolResult:
        """Phân giải tên miền hoặc hostname thành danh sách địa chỉ IPv4 và IPv6.

        Args:
            host: Hostname trong mạng được cấp phép (ví dụ: localhost).
        """
        return await _contract_result("dns_lookup", dns_lookup_impl(name=host, settings=cfg))

    @mcp.tool()
    async def check_port(
        host: Annotated[str, Field(strict=True, min_length=1, max_length=253)],
        port: Annotated[int, Field(strict=True, ge=1, le=65535)],
        timeout_sec: Annotated[float, Field(strict=True, ge=0.5, le=5, allow_inf_nan=False)] | None = None,
    ) -> CallToolResult:
        """Kiểm tra một cổng TCP trên máy nội bộ được phép có đang mở hay không.

        Args:
            host: Địa chỉ IP hoặc tên miền nội bộ cần kiểm tra.
            port: Số hiệu cổng TCP (1 đến 65535).
            timeout_sec: Thời gian chờ TCP (0.5 đến 5 giây); bỏ qua/null để dùng cấu hình server.
        """
        return await _contract_result("check_port", check_port_impl(
            host=host, port=port, timeout_sec=timeout_sec, settings=cfg))

    @mcp.tool()
    async def read_log(
        log_id: Annotated[str, Field(strict=True, min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")],
        max_lines: Annotated[int, Field(strict=True, ge=1, le=50)] = 20,
    ) -> CallToolResult:
        """Đọc nhật ký vận hành trong thư mục được cấp phép (chỉ đọc, giới hạn dung lượng).

        Args:
            log_id: Mã tệp nhật ký vận hành đã cấu hình.
            max_lines: Số dòng tối đa cần đọc (1 đến 50, mặc định 20).
        """
        return await _contract_result("read_log", read_log_impl(log_id=log_id, max_lines=max_lines, settings=cfg))

    return mcp


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments, falling back to environment configuration."""
    env_cfg = Settings.from_env()
    parser = argparse.ArgumentParser(description="NetOps MCP Server (Nhóm 3)")
    parser.add_argument(
        "--transport",
        choices=["streamable-http", "stdio"],
        default=env_cfg.transport,
        help="Kênh truyền MCP (mặc định: streamable-http)",
    )
    parser.add_argument("--host", default=env_cfg.host, help="Host bind cho Streamable HTTP")
    parser.add_argument("--port", type=int, default=env_cfg.port, help="Port bind cho Streamable HTTP")
    parser.add_argument(
        "--path",
        default=env_cfg.streamable_http_path,
        help="Endpoint path cho Streamable HTTP (mặc định: /mcp)",
    )
    return parser.parse_args()


def main() -> None:
    """Run the MCP server with the selected transport."""
    args = parse_args()
    settings = replace(Settings.from_env(), transport=args.transport, host=args.host,
                       port=args.port, streamable_http_path=args.path)
    mcp = create_mcp_server(settings)

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(
            transport="streamable-http",
            host=args.host,
            port=args.port,
            streamable_http_path=args.path,
        )


if __name__ == "__main__":
    main()
