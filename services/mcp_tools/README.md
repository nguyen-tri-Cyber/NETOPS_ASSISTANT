# Nhóm 3 – MCP Server thật

Module này bổ sung MCP SDK thật bên cạnh `main.py` mock của Starter Kit. Chỉ thay đổi trong `services/mcp_tools/`; Agent và contract chung không bị sửa.

## Cài và chạy từ gốc NETOPS_ASSISTANT

Repo chung hướng dẫn Python 3.13. Module và bộ test được chạy trên Windows/Python 3.10.10 trong lượt tích hợp này; cần xác nhận lại Python 3.13 ở máy demo chung.

```powershell
Set-Location D:\NETOPS_ASSISTANT
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r services/mcp_tools/requirements.txt
.\.venv\Scripts\python.exe -m services.mcp_tools.server --host 127.0.0.1 --port 8002
```

Nếu dùng Python 3.10 hiện có để thử module: thay lệnh tạo venv bằng `python -m venv .venv`. Không copy `.venv`, `.git`, cache hay dependency từ dự án riêng vào Git.

MCP thật: **http://127.0.0.1:8002/mcp**. Dừng Ctrl+C. `python -m uvicorn services.mcp_tools.main:app --port 8002` và `scripts/run_demo.py` vẫn dùng mock cũ; dừng mock trước khi chạy server thật cùng cổng. Không coi `/mock/rpc` là MCP chuẩn.

Client mẫu (cửa sổ thứ hai, từ gốc repo):

```powershell
.\.venv\Scripts\python.exe -m services.mcp_tools.demo_client
```

Stdio tùy chọn:

```powershell
.\.venv\Scripts\python.exe -m services.mcp_tools.server --transport stdio
```

## Cấu trúc module

- `server.py`: đăng ký ba tool, Streamable HTTP/stdio và ánh xạ ToolResult chung.
- `config.py`, `security.py`, `tools.py`: cấu hình, validate, allowlist, DNS/Ping/TCP thật.
- `demo_client.py`: ví dụ MCP Client SDK cho Nhóm 4.
- `main.py`: mock gốc, giữ tương thích demo cũ.
- `tool_schemas.json`: schema thật xuất từ SDK; không thay snapshot fixture trong `contracts/`.
- `tests/`: test riêng Nhóm 3; `evidence/`: kết quả test/Inspector bản tích hợp.
- `.env.example`, `requirements.txt`, `AI_LOG.md`: cấu hình mẫu, dependency và nhật ký AI của module.

## Contract bàn giao Nhóm 4

Dùng `mcp==2.3.0` (MCPServer là tên mới của FastMCP trong SDK v2). Client SDK gọi `list_tools()` để lấy schema thật, chỉ cấp ba tool đã triển khai:

| Tool | Arguments |
|---|---|
| ping_host | `host`: string; `count`: integer 1..4, mặc định 2 |
| dns_lookup | `host`: string |
| check_port | `host`: string; `port`: integer 1..65535; `timeout_sec`: 0.5..5 hoặc null/bỏ qua |

`structuredContent` và content text JSON dùng ToolResult từ `shared/contracts.py`:

```json
{"name":"check_port","ok":true,"simulated":false,"data":{"host":"127.0.0.1","resolved_ip":"127.0.0.1","port":8002,"status":"open","open":true,"rtt_ms":0.6},"error":null}
```

Ví dụ minh họa cấu trúc, không phải phép đo. DNS trả `data.host`, `data.addresses/ipv4/ipv6`; Ping trả `data.reachable/output/count/returncode`. Cổng đóng là thao tác kiểm tra hoàn tất: `ok:true`, `data.open:false`; lỗi thực thi/phạm vi trả `ok:false`, `isError:true`, `simulated:false`. SDK có thể trả lỗi schema trước implementation mà không có ToolResult; Nhóm 4 phải xử lý `is_error` và trường structured_content bị thiếu.

Thuộc tính Python SDK v2 là `result.is_error`, `result.structured_content`, `tool.input_schema`; JSON vẫn dùng camelCase. Xem client mẫu. `read_log` chưa triển khai, không đưa vào allowed_tools khi kết nối thật.

`contracts/tool_schemas.json` hiện là snapshot mock có enum fixture; không tự sửa file chung này. Chọn schema thật từ MCP và thống nhất với PM/G2/G4 trước khi cập nhật contract chung. Agent hiện vẫn gọi mock, chưa có bằng chứng luồng UI → LLM → MCP thật.

## Giới hạn mạng và timeout

Mặc định **chỉ 127.0.0.1/32 và ::1/128**. Private IP không tự động được phép. Ví dụ cấu hình dưới chỉ hợp lệ nếu 192.168.50.20 là thiết bị lab được cấp phép:

```powershell
$env:ALLOWED_NETWORKS = '127.0.0.1/32,::1/128,192.168.50.20/32'
$env:DNS_TIMEOUT_SEC = '3'
$env:PING_TIMEOUT_SEC = '10'
$env:PORT_CHECK_TIMEOUT_SEC = '2'
```

`.env.example` là mẫu, chương trình không tự nạp `.env`. CLI hỗ trợ `--transport`, `--host`, `--port`, `--path`; biến môi trường MCP_TRANSPORT, MCP_HOST, MCP_PORT (mặc định 8002), MCP_HTTP_PATH (mặc định /mcp), LOG_LEVEL.

Cả ba tool kiểm tra mọi IP sau phân giải; một IP ngoài phạm vi làm cả yêu cầu bị từ chối. Ping/TCP dùng IP đã xác minh, không phân giải lại khi kết nối. DNS A/AAAA dùng resolver OS/cache/hosts; có thể truy vấn resolver trước khi biết IP để kiểm tra phạm vi; không hỗ trợ record MX/TXT/PTR tùy chọn.

Timeout config phải hữu hạn: DNS (0,10], Ping (0,30], TCP (0,5] giây. Timeout TCP từ client 0.5..5; bỏ qua/null dùng config. Tổng thời gian gồm DNS + thao tác + lập lịch. DNS timeout ngừng chờ nhưng không cưỡng bức dừng worker resolver OS. TCP closed/filtered không phân biệt chắc chắn đóng cổng với firewall. Ping Windows xác minh dấu hiệu echo reply, tránh exit 0 với host unreachable; locale/OS khác chưa thử.

Ping không dùng shell. Audit implementation ghi stderr, không trộn stdout stdio; lỗi schema trước implementation có thể chỉ nằm trong log SDK.

## Máy Nhóm 4 khác máy Nhóm 3

Nhóm 3 bind IP LAN thật, ví dụ `--host 192.168.50.10 --port 8002`; Nhóm 4 dùng URL `http://192.168.50.10:8002/mcp`. Firewall chỉ cho phép nguồn lab cần thiết. ALLOWED_NETWORKS kiểm soát đích tool, không kiểm soát IP client. Arguments 127.0.0.1 luôn chỉ máy chạy server Nhóm 3.

Module dành cho lab tin cậy, chưa có auth/TLS/chống tải lớn; không public Internet. Kết nối hai máy thật và target lab ngoài loopback chưa kiểm thử trong lượt tích hợp.

## Kiểm thử và Inspector

```powershell
.\.venv\Scripts\python.exe -m pytest services/mcp_tools/tests -q
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Inspector 2.17.0 cần Node `^22.23.4 || ^24.22.1 || >=26.12.1`. Node 24.9.0 chưa đủ; có thể dùng runtime tạm:

```powershell
npm exec --yes --cache "$env:TEMP/netops-inspector-npm" --package=node@24.22.1 --package=@modelcontextprotocol/inspector@2.17.0 -- mcp-inspector --web --transport http --server-url http://127.0.0.1:8002/mcp --protocol-era modern
```

Mở URL in ra, connect, xem Tools và chạy:

| Ca | Input | Kỳ vọng |
|---|---|---|
| DNS | dns_lookup: host=localhost | Loopback, ok=true, simulated=false |
| Ping | ping_host: host=127.0.0.1,count=1 | reachable=true |
| TCP mở | check_port: host=127.0.0.1,port=8002 | open=true khi server đang chạy |
| TCP đóng | Một cổng loopback được xác nhận không có listener | open=false |
| Ngoài phạm vi | ping_host: host=8.8.8.8 | isError=true, không gửi Ping |
| Injection | ping_host: host="127.0.0.1; whoami" | isError=true |
| Port sai | check_port: host=127.0.0.1,port=70000 | isError=true |

Lưu ảnh và export JSON-RPC tools/list/tools/call khi demo. `evidence/RESULTS.md` ghi phần đã chạy và chưa chạy của bản tích hợp. Bằng chứng dự án riêng trước tích hợp không thay thế bằng chứng contract bản này.
