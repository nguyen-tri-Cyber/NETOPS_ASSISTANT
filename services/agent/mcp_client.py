"""Client thực thi công cụ mạng qua giao thức JSON-RPC 2.0 tới MCP Server (Nhóm 3)."""
import os
from typing import Any
import httpx
from shared.contracts import ToolResult

TOOLS_BASE_URL = os.getenv("TOOLS_BASE_URL", "http://127.0.0.1:8002").rstrip("/")
TOOLS_ENDPOINT = os.getenv("TOOLS_RPC_PATH", "/mock/rpc")
TOOL_TIMEOUT = float(os.getenv("TOOL_TIMEOUT_SECONDS", "5.0"))


class MCPExecutionError(Exception):
    """Lỗi phát sinh khi thực thi công cụ trên MCP Server."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


async def execute_mcp_tool(
    client: httpx.AsyncClient, call_id: str, tool_call: Any
) -> ToolResult:
    """Gửi yêu cầu JSON-RPC 2.0 tới MCP Server và kiểm tra cấu trúc kết quả."""
    rpc_payload = {
        "jsonrpc": "2.0",
        "id": call_id,
        "method": "tools/call",
        "params": tool_call.model_dump(),
    }

    try:
        response = await client.post(
            f"{TOOLS_BASE_URL}{TOOLS_ENDPOINT}",
            json=rpc_payload,
            timeout=httpx.Timeout(TOOL_TIMEOUT, connect=3.0),
        )
        response.raise_for_status()
        body = response.json()

        if body.get("id") != call_id or "error" in body:
            err_detail = body.get("error", {}).get("message", "Phản hồi JSON-RPC không hợp lệ.")
            raise MCPExecutionError("MCP_RPC_ERROR", err_detail)

        structured = body.get("result", {}).get("structuredContent")
        if structured is None:
            raise MCPExecutionError("MCP_INVALID_FORMAT", "Thiếu trường structuredContent từ MCP Server.")

        result = ToolResult.model_validate(structured)
        if result.name != tool_call.name:
            raise MCPExecutionError(
                "MCP_TOOL_MISMATCH",
                f"Tên công cụ trả về ({result.name}) không khớp với yêu cầu ({tool_call.name}).",
            )

        return result

    except httpx.TimeoutException as exc:
        raise MCPExecutionError(
            "TOOL_TIMEOUT",
            f"Công cụ '{tool_call.name}' vượt quá thời gian chờ ({TOOL_TIMEOUT}s).",
        ) from exc
    except MCPExecutionError:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise MCPExecutionError(
            "MCP_CONNECTION_ERROR",
            f"Không thể thực thi công cụ '{tool_call.name}': {exc}",
        ) from exc