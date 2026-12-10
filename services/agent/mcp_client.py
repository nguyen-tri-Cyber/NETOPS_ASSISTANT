"""Client thực thi công cụ mạng qua giao thức JSON-RPC 2.0 tới MCP Server (Nhóm 3)."""
import os
import asyncio
from shared.contracts import ToolResult

TOOLS_BASE_URL = os.getenv("TOOLS_BASE_URL", "http://127.0.0.1:8002").rstrip("/")
TOOL_TIMEOUT = float(os.getenv("TOOL_TIMEOUT_SECONDS", "15.0"))


async def execute_real_mcp_tool(client, call_id, tool_call):
    """MCP SDK 2.3 lifecycle over Streamable HTTP; never call the fixture."""
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    try:
        token = os.getenv("NETOPS_TOOLS_TOKEN", "")
        if not token:
            raise MCPExecutionError("MCP_NOT_CONFIGURED", "NETOPS_TOOLS_TOKEN is required.")
        async with asyncio.timeout(TOOL_TIMEOUT):
            async with httpx2.AsyncClient(
                headers={"Authorization": f"Bearer {token}"}, timeout=TOOL_TIMEOUT, trust_env=False
            ) as transport:
                async with streamable_http_client(
                    os.getenv("MCP_SERVER_URL", f"{TOOLS_BASE_URL}/mcp"), http_client=transport
                ) as streams:
                    async with ClientSession(*streams, read_timeout_seconds=TOOL_TIMEOUT) as session:
                        await session.initialize()
                        listed = await session.list_tools()
                        if tool_call.name not in {t.name for t in listed.tools}:
                            raise MCPExecutionError("MCP_TOOL_MISSING", "MCP không cung cấp công cụ yêu cầu.")
                        raw = await session.call_tool(tool_call.name, tool_call.arguments)
                        result = ToolResult.model_validate(raw.structured_content)
                        if result.name != tool_call.name or result.simulated or raw.is_error == result.ok:
                            raise MCPExecutionError("MCP_INVALID_RESULT", "Kết quả MCP không nhất quán hoặc là mock.")
                        return result
    except TimeoutError as exc:
        raise MCPExecutionError("TOOL_TIMEOUT", "MCP quá thời gian chờ.") from exc
    except MCPExecutionError:
        raise
    except Exception as exc:
        # SDK task groups wrap failures; don't expose transport internals or credentials.
        raise MCPExecutionError("MCP_CONNECTION_ERROR", "Không đọc được kết quả MCP thật.") from exc


class MCPExecutionError(Exception):
    """Lỗi phát sinh khi thực thi công cụ trên MCP Server."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)
