"""Client Streamable HTTP tối thiểu cho Nhóm 4 (MCP SDK 2.3.0)."""

import argparse
import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def demo(url: str, tcp_port: int) -> None:
    async with streamable_http_client(url) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=20) as client:
            await client.initialize()
            tools = await client.list_tools()
            print(json.dumps({"tools": [tool.name for tool in tools.tools]}, ensure_ascii=False))
            for name, arguments in [
                ("dns_lookup", {"host": "localhost"}),
                ("ping_host", {"host": "127.0.0.1", "count": 1}),
                ("check_port", {"host": "127.0.0.1", "port": tcp_port}),
            ]:
                result = await client.call_tool(name, arguments)
                print(json.dumps({"tool": name, "result": result.model_dump(by_alias=True)},
                                 ensure_ascii=False, indent=2))
                if result.is_error:
                    raise RuntimeError(f"Tool {name} trả lỗi; xem kết quả phía trên.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Demo ba tool của Nhóm 3 qua MCP HTTP")
    parser.add_argument("--url", default="http://127.0.0.1:8002/mcp")
    parser.add_argument("--tcp-port", type=int, default=8002)
    args = parser.parse_args()
    if not 1 <= args.tcp_port <= 65535:
        parser.error("--tcp-port phải trong 1..65535")
    asyncio.run(demo(args.url, args.tcp_port))


if __name__ == "__main__":
    main()
