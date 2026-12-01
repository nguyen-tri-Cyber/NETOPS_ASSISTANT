# Báo cáo kết quả Lab 7.2 — MCP Server (stdio & Streamable HTTP)

- Thời điểm chạy: `2026-12-01T14:28:51.436089+00:00`
- SDK sử dụng: Python `mcp==2.3.0` (`MCPServer`), 4 công cụ: `ping_host`, `dns_lookup`, `check_port`, `read_log`.
- Phiên bản giao thức đàm phán qua `initialize()`: `2025-11-25` (được `services/agent/mcp_client.py` sử dụng).
- Phiên bản giao thức kiểm chứng qua `discover()` không cần `initialize()`: `2026-07-28`.

## 1. Đối chiếu giao thức SDK 2.3.0 vs đặc tả giáo trình `2026-07-28`

| Khía cạnh | Quan sát qua `initialize()` (Agent path) | Quan sát qua `discover()` (`2026-07-28` path) | Mô tả `2026-07-28` trong Chương 7 (mục 7.3.4) |
|---|---|---|---|
| Phiên bản giao thức & header HTTP | Đàm phán `2025-11-25`, gửi `mcp-protocol-version: 2025-11-25` | `supported_versions=[2026-07-28]`, gửi `mcp-protocol-version: 2026-07-28`, `mcp-method: tools/call`, `mcp-name: ping_host` | `MCP-Protocol-Version: 2026-07-28` + `Mcp-Method` + `Mcp-Name` |
| Khởi tạo (`initialize`) | Client gửi `initialize` rồi `notifications/initialized` trước `tools/list` / `tools/call` | Không gửi `initialize`; `tools/list` (`4 tools`) và `tools/call` (`ok=True`) chạy trực tiếp | Đặc tả mới bỏ bước bắt tay `initialize` |
| Trạng thái phiên HTTP | `stateless_http=True, json_response=True`, không phát `Mcp-Session-Id` | Không phát `Mcp-Session-Id` | Lõi phi trạng thái, không dùng `Mcp-Session-Id` |

## 2. Kết quả kiểm thử công cụ & từ chối đầu vào tấn công (stdio & Streamable HTTP)

| Kênh | Công cụ / Ca thử | Tham số | Kết quả thực tế |
|---|---|---|---|
| stdio | `dns_lookup` | `{"host": "localhost"}` | isError=False, ok=True, error=None |
| stdio | `ping_host` | `{"host": "127.0.0.1", "count": 1}` | isError=False, ok=True, error=None |
| stdio | `check_port` | `{"host": "127.0.0.1", "port": 60383}` | isError=False, ok=True, error=None |
| stdio | `read_log` | `{"log_id": "sample", "max_lines": 5}` | isError=False, ok=True, error=None |
| stdio | `ping_host` | `{"host": "8.8.8.8"}` | isError=True, ok=False, error=Địa chỉ 8.8.8.8 nằm ngoài dải mạng được phép. |
| stdio | `ping_host` | `{"host": "127.0.0.1; whoami"}` | isError=True, ok=False, error=Host chứa ký tự không hợp lệ hoặc có dấu hiệu chèn lệnh: '127.0.0.1; whoami' |
| stdio | `ping_host` | `{"host": "127.0.0.1 && dir"}` | isError=True, ok=False, error=Host chứa ký tự không hợp lệ hoặc có dấu hiệu chèn lệnh: '127.0.0.1 && dir' |
| stdio | `read_log` | `{"log_id": "../.env"}` | isError=True, ok=None, error=None |
| stdio | `check_port` | `{"host": "127.0.0.1", "port": 70000}` | isError=True, ok=None, error=None |
| Streamable HTTP | `dns_lookup` | `{"host": "localhost"}` | isError=False, ok=True, error=None |
| Streamable HTTP | `ping_host` | `{"host": "127.0.0.1", "count": 1}` | isError=False, ok=True, error=None |
| Streamable HTTP | `check_port` | `{"host": "127.0.0.1", "port": 60389}` | isError=False, ok=True, error=None |
| Streamable HTTP | `read_log` | `{"log_id": "sample", "max_lines": 5}` | isError=False, ok=True, error=None |
| Streamable HTTP | `ping_host` | `{"host": "8.8.8.8"}` | isError=True, ok=False, error=Địa chỉ 8.8.8.8 nằm ngoài dải mạng được phép. |
| Streamable HTTP | `ping_host` | `{"host": "127.0.0.1; whoami"}` | isError=True, ok=False, error=Host chứa ký tự không hợp lệ hoặc có dấu hiệu chèn lệnh: '127.0.0.1; whoami' |
| Streamable HTTP | `ping_host` | `{"host": "127.0.0.1 && dir"}` | isError=True, ok=False, error=Host chứa ký tự không hợp lệ hoặc có dấu hiệu chèn lệnh: '127.0.0.1 && dir' |
| Streamable HTTP | `read_log` | `{"log_id": "../.env"}` | Schema/Validation rejected: `{}` |
| Streamable HTTP | `check_port` | `{"host": "127.0.0.1", "port": 70000}` | Schema/Validation rejected: `{'content': [{'text': 'Error executing tool check_port: 1 validation error for check_portArguments\nport\n  Input should be less than or equal to 65535 [type=less_than_equal, input_value=70000, input_type=int]\n    For further information visit https://errors.pydantic.dev/2.14/v/less_than_equal', 'type': 'text'}], 'isError': True}` |

## 3. Header HTTP quan sát được trên Streamable HTTP (`/mcp`)

### 3a. Qua `initialize()` (`2025-11-25`)

```json
{
  "host": "127.0.0.1:60389",
  "accept-encoding": "gzip, deflate",
  "connection": "keep-alive",
  "user-agent": "python-httpx/0.28.1",
  "accept": "application/json, text/event-stream",
  "content-type": "application/json",
  "mcp-protocol-version": "2025-11-25",
  "content-length": "110"
}
```

### 3b. Qua `discover()` (`2026-07-28`)

```json
{
  "host": "127.0.0.1:60389",
  "accept-encoding": "gzip, deflate",
  "connection": "keep-alive",
  "user-agent": "python-httpx/0.28.1",
  "accept": "application/json, text/event-stream",
  "content-type": "application/json",
  "mcp-protocol-version": "2026-07-28",
  "mcp-method": "tools/call",
  "mcp-name": "ping_host",
  "content-length": "302"
}
```

- Chi tiết đầy đủ thông điệp JSON-RPC và audit log đã lưu tại [stdio_trace.json](stdio_trace.json) và [http_trace.json](http_trace.json).
- Bằng chứng chạy thật qua `@modelcontextprotocol/inspector@2.17.0 --cli` cho cả hai kênh đã lưu tại [inspector_stdio_results.json](inspector_stdio_results.json) (đủ 4 tool hợp lệ + chặn `8.8.8.8`, `127.0.0.1; whoami`, `../.env` với `isError: true`) và [inspector_http_results.json](inspector_http_results.json).
