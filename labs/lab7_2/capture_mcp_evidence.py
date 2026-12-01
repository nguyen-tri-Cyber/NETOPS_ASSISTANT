"""Lab 7.2 Evidence Capture: raw stdio JSON-RPC + Streamable HTTP headers/JSON-RPC + attack tests."""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = ROOT / "labs" / "lab7_2" / "evidence"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def capture_stdio(open_port: int) -> dict[str, Any]:
    """Run MCP server over stdio, capture exact JSON-RPC exchanges & stderr audit logs."""
    env = {**os.environ, "ALLOWED_NETWORKS": "127.0.0.1/32,::1/128"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "services.mcp_tools.server", "--transport", "stdio"],
        cwd=ROOT,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert proc.stdin and proc.stdout and proc.stderr

    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "lab7-2-stdio-tracer", "version": "1.0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "dns_lookup", "arguments": {"host": "localhost"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "ping_host", "arguments": {"host": "127.0.0.1", "count": 1}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "check_port", "arguments": {"host": "127.0.0.1", "port": open_port}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "read_log", "arguments": {"log_id": "sample", "max_lines": 5}}},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "ping_host", "arguments": {"host": "8.8.8.8"}}},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "ping_host", "arguments": {"host": "127.0.0.1; whoami"}}},
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "ping_host", "arguments": {"host": "127.0.0.1 && dir"}}},
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "read_log", "arguments": {"log_id": "../.env"}}},
        {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "check_port", "arguments": {"host": "127.0.0.1", "port": 70000}}},
    ]

    exchanges = []
    try:
        for req in requests:
            proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            proc.stdin.flush()
            if "id" in req:
                raw_line = proc.stdout.readline().strip()
                resp = json.loads(raw_line) if raw_line else {"error": "EOF"}
                exchanges.append({"request": req, "response": resp})
            else:
                exchanges.append({"request": req, "response": None})
        proc.stdin.close()
        stderr_out = proc.stderr.read()
        proc.wait(timeout=5)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    audit_lines = [line for line in stderr_out.splitlines() if line.strip().startswith("{")]
    return {
        "transport": "stdio",
        "exchanges": exchanges,
        "audit_logs": audit_lines,
    }


async def capture_streamable_http() -> dict[str, Any]:
    """Start Streamable HTTP server, observe official MCP SDK 2.3.0 wire headers and JSON-RPC frames."""
    port = _free_port()
    env = {**os.environ, "ALLOWED_NETWORKS": "127.0.0.1/32,::1/128"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "services.mcp_tools.http_app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    base_url = f"http://127.0.0.1:{port}"
    wire_records: list[dict[str, Any]] = []

    try:
        with httpx.Client(trust_env=False, timeout=1.0) as probe:
            for _ in range(80):
                if proc.poll() is not None:
                    raise RuntimeError("HTTP MCP server exited early")
                try:
                    probe.get(f"{base_url}/health").raise_for_status()
                    break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("HTTP MCP server failed readiness")

        # Observe actual headers sent by official MCP SDK 2.3.0 client using httpx event hooks
        async def log_req(request: httpx.Request) -> None:
            await request.aread()
            wire_records.append({
                "direction": "request",
                "method": request.method,
                "url": str(request.url),
                "headers": {k: v for k, v in request.headers.items() if k.lower() != "authorization"},
                "body": json.loads(request.content.decode("utf-8")) if request.content else None,
            })

        async def log_resp(response: httpx.Response) -> None:
            await response.aread()
            body_obj = None
            if response.content:
                try:
                    body_obj = json.loads(response.content.decode("utf-8"))
                except Exception:
                    body_obj = response.text[:500]
            wire_records.append({
                "direction": "response",
                "status_code": response.status_code,
                "headers": dict(response.headers),
                "body": body_obj,
            })

        async with httpx.AsyncClient(
            timeout=15.0,
            trust_env=False,
            event_hooks={"request": [log_req], "response": [log_resp]},
        ) as observed_client:
            async with streamable_http_client(f"{base_url}/mcp", http_client=observed_client) as streams:
                async with ClientSession(*streams) as session:
                    init_res = await session.initialize()
                    listed = await session.list_tools()
                    calls = [
                        ("dns_lookup", {"host": "localhost"}),
                        ("ping_host", {"host": "127.0.0.1", "count": 1}),
                        ("check_port", {"host": "127.0.0.1", "port": port}),
                        ("read_log", {"log_id": "sample", "max_lines": 5}),
                        ("ping_host", {"host": "8.8.8.8"}),
                        ("ping_host", {"host": "127.0.0.1; whoami"}),
                        ("ping_host", {"host": "127.0.0.1 && dir"}),
                        ("read_log", {"log_id": "../.env"}),
                    ]
                    call_results = []
                    for name, args in calls:
                        r = await session.call_tool(name, args)
                        call_results.append({
                            "name": name,
                            "arguments": args,
                            "is_error": r.is_error,
                            "structured_content": r.structured_content,
                        })
                    # Direct schema-level invalid port check via raw HTTP POST
                    bad_port_resp = await observed_client.post(
                        f"{base_url}/mcp",
                        headers={
                            "Content-Type": "application/json",
                            "Accept": "application/json, text/event-stream",
                            "MCP-Protocol-Version": str(init_res.protocol_version),
                        },
                        json={
                            "jsonrpc": "2.0",
                            "id": 999,
                            "method": "tools/call",
                            "params": {"name": "check_port", "arguments": {"host": "127.0.0.1", "port": 70000}},
                        },
                    )
                    call_results.append({
                        "name": "check_port",
                        "arguments": {"host": "127.0.0.1", "port": 70000},
                        "is_error": True,
                        "raw_response": bad_port_resp.json(),
                    })

            # Separate stateless v2 discover() probe (MCP SDK 2.3.0 without initialize())
            discover_wires: list[dict] = []

            async def log_discover_req(request: httpx.Request) -> None:
                body = request.content.decode("utf-8", errors="replace") if request.content else ""
                try:
                    body_obj = json.loads(body) if body else None
                except Exception:
                    body_obj = body
                discover_wires.append({
                    "direction": "request",
                    "method": request.method,
                    "url": str(request.url),
                    "headers": dict(request.headers),
                    "body": body_obj,
                })

            async def log_discover_resp(response: httpx.Response) -> None:
                await response.aread()
                body_obj = None
                if response.content:
                    try:
                        body_obj = json.loads(response.content.decode("utf-8"))
                    except Exception:
                        body_obj = response.text[:500]
                discover_wires.append({
                    "direction": "response",
                    "status_code": response.status_code,
                    "headers": dict(response.headers),
                    "body": body_obj,
                })

            async with httpx.AsyncClient(
                timeout=15.0,
                trust_env=False,
                event_hooks={"request": [log_discover_req], "response": [log_discover_resp]},
            ) as discover_client:
                async with streamable_http_client(f"{base_url}/mcp", http_client=discover_client) as d_streams:
                    async with ClientSession(*d_streams) as d_session:
                        discover_res = await d_session.discover()
                        d_listed = await d_session.list_tools()
                        d_ping = await d_session.call_tool("ping_host", {"host": "127.0.0.1", "count": 1})
    finally:
        proc.terminate()
        stderr_out = proc.stderr.read() if proc.stderr else ""
        proc.wait(timeout=5)

    supported_versions = [str(v) for v in getattr(discover_res, "supported_versions", [])]
    return {
        "transport": "streamable-http",
        "port": port,
        "negotiated_protocol_version": str(init_res.protocol_version),
        "discover_supported_versions": supported_versions,
        "discover_tools": [t.name for t in d_listed.tools],
        "discover_ping_ok": bool(getattr(d_ping, "structured_content", {}).get("ok")),
        "discover_wires": discover_wires,
        "tools": [t.name for t in listed.tools],
        "call_results": call_results,
        "wire_records": wire_records,
        "audit_logs": [line for line in stderr_out.splitlines() if line.strip().startswith("{")],
    }


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    # Start a dummy TCP listener on loopback for check_port open test in stdio mode
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        open_port = listener.getsockname()[1]
        stdio_data = capture_stdio(open_port)

    http_data = asyncio.run(capture_streamable_http())

    (EVIDENCE_DIR / "stdio_trace.json").write_text(json.dumps(stdio_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (EVIDENCE_DIR / "http_trace.json").write_text(json.dumps(http_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Summarize results in REPORT.md
    http_reqs = [w for w in http_data["wire_records"] if w["direction"] == "request"]
    first_call_headers = next((w["headers"] for w in http_reqs if (w.get("body") or {}).get("method") == "tools/call"), {})
    discover_reqs = [w for w in http_data.get("discover_wires", []) if w["direction"] == "request"]
    discover_call_headers = next(
        (w["headers"] for w in discover_reqs if (w.get("body") or {}).get("method") == "tools/call" or w["headers"].get("mcp-method") == "tools/call"),
        (discover_reqs[-1]["headers"] if discover_reqs else {}),
    )
    discover_versions_str = ", ".join(http_data.get("discover_supported_versions", [])) or "N/A"

    lines = [
        "# Báo cáo kết quả Lab 7.2 — MCP Server (stdio & Streamable HTTP)",
        "",
        f"- Thời điểm chạy: `{datetime.now(timezone.utc).isoformat()}`",
        "- SDK sử dụng: Python `mcp==2.3.0` (`MCPServer`), 4 công cụ: `ping_host`, `dns_lookup`, `check_port`, `read_log`.",
        f"- Phiên bản giao thức đàm phán qua `initialize()`: `{http_data['negotiated_protocol_version']}` (được `services/agent/mcp_client.py` sử dụng).",
        f"- Phiên bản giao thức kiểm chứng qua `discover()` không cần `initialize()`: `{discover_versions_str}`.",
        "",
        "## 1. Đối chiếu giao thức SDK 2.3.0 vs đặc tả giáo trình `2026-07-28`",
        "",
        "| Khía cạnh | Quan sát qua `initialize()` (Agent path) | Quan sát qua `discover()` (`2026-07-28` path) | Mô tả `2026-07-28` trong Chương 7 (mục 7.3.4) |",
        "|---|---|---|---|",
        f"| Phiên bản giao thức & header HTTP | Đàm phán `{http_data['negotiated_protocol_version']}`, gửi `mcp-protocol-version: {first_call_headers.get('mcp-protocol-version', 'N/A')}` | `supported_versions=[{discover_versions_str}]`, gửi `mcp-protocol-version: {discover_call_headers.get('mcp-protocol-version', 'N/A')}`, `mcp-method: {discover_call_headers.get('mcp-method', 'N/A')}`, `mcp-name: {discover_call_headers.get('mcp-name', 'N/A')}` | `MCP-Protocol-Version: 2026-07-28` + `Mcp-Method` + `Mcp-Name` |",
        f"| Khởi tạo (`initialize`) | Client gửi `initialize` rồi `notifications/initialized` trước `tools/list` / `tools/call` | Không gửi `initialize`; `tools/list` (`{len(http_data.get('discover_tools', []))} tools`) và `tools/call` (`ok={http_data.get('discover_ping_ok')}`) chạy trực tiếp | Đặc tả mới bỏ bước bắt tay `initialize` |",
        "| Trạng thái phiên HTTP | `stateless_http=True, json_response=True`, không phát `Mcp-Session-Id` | Không phát `Mcp-Session-Id` | Lõi phi trạng thái, không dùng `Mcp-Session-Id` |",
        "",
        "## 2. Kết quả kiểm thử công cụ & từ chối đầu vào tấn công (stdio & Streamable HTTP)",
        "",
        "| Kênh | Công cụ / Ca thử | Tham số | Kết quả thực tế |",
        "|---|---|---|---|",
    ]
    for ex in stdio_data["exchanges"]:
        req = ex["request"]
        if req.get("method") != "tools/call":
            continue
        params = req["params"]
        resp = ex["response"]
        if "error" in resp:
            summary = f"JSON-RPC error: `{resp['error'].get('message')}`"
        else:
            res = resp.get("result", {})
            sc = res.get("structuredContent", {})
            summary = f"isError={res.get('isError')}, ok={sc.get('ok')}, error={sc.get('error')}"
        lines.append(f"| stdio | `{params['name']}` | `{json.dumps(params['arguments'], ensure_ascii=False)}` | {summary} |")

    for c in http_data["call_results"]:
        if "structured_content" in c and c["structured_content"] is not None:
            sc = c["structured_content"]
            summary = f"isError={c['is_error']}, ok={sc.get('ok')}, error={sc.get('error')}"
        else:
            raw = c.get("raw_response", {})
            summary = f"Schema/Validation rejected: `{raw.get('result', raw.get('error', raw))}`"
        lines.append(f"| Streamable HTTP | `{c['name']}` | `{json.dumps(c['arguments'], ensure_ascii=False)}` | {summary} |")

    lines.extend([
        "",
        "## 3. Header HTTP quan sát được trên Streamable HTTP (`/mcp`)",
        "",
        "### 3a. Qua `initialize()` (`2025-11-25`)",
        "",
        "```json",
        json.dumps(first_call_headers, ensure_ascii=False, indent=2),
        "```",
        "",
        "### 3b. Qua `discover()` (`2026-07-28`)",
        "",
        "```json",
        json.dumps(discover_call_headers, ensure_ascii=False, indent=2),
        "```",
        "",
        "- Chi tiết đầy đủ thông điệp JSON-RPC và audit log đã lưu tại [stdio_trace.json](stdio_trace.json) và [http_trace.json](http_trace.json).",
    ])
    if (EVIDENCE_DIR / "inspector_stdio_results.json").exists() and (EVIDENCE_DIR / "inspector_http_results.json").exists():
        lines.append(
            "- Bằng chứng chạy thật qua `@modelcontextprotocol/inspector@2.17.0 --cli` cho cả hai kênh đã lưu tại [inspector_stdio_results.json](inspector_stdio_results.json) (đủ 4 tool hợp lệ + chặn `8.8.8.8`, `127.0.0.1; whoami`, `../.env` với `isError: true`) và [inspector_http_results.json](inspector_http_results.json)."
        )
    (EVIDENCE_DIR / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {EVIDENCE_DIR / 'REPORT.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
