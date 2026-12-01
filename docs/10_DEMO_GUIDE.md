# Hướng dẫn demo tích hợp — 01/12/2026

Python 3.12+ (đã kiểm thử trên Windows), OpenSSL cho TLS, Node.js cho kiểm thử UI. Chạy tại thư mục gốc:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe scripts/run_demo.py
```

Nếu `python` đang là 3.10, dùng executable Python 3.12+ để tạo venv. Linux/macOS dùng `.venv/bin/python`. Lệnh trên nối bốn service **mock**, không cần key.

Chế độ thật: nhập key kín, chọn model được tài khoản cấp quyền:

```powershell
$secret = Read-Host 'Gemini API key' -AsSecureString
$env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
$env:GEMINI_MODEL = '<model-id-duoc-cap-quyen>'
$env:ALLOWED_NETWORKS = '127.0.0.1/32,::1/128'
.venv\Scripts\python.exe scripts/run_demo.py --mode real
```

Mở http://127.0.0.1:3000. Cổng 3000/8000/8001/8002 phải trống. Runner kiểm tra cổng, đợi health, Ctrl+C dừng tiến trình con. Khi chạy `--mode real` (hoặc `LLM_MODE=gemini`), nếu biến môi trường chưa đặt trong terminal, runner và Gateway sẽ đọc bổ sung từ tệp `.env` cục bộ (đã gitignore); biến đặt trực tiếp trong terminal luôn được ưu tiên.

Câu hỏi thật gợi ý: `Ping 127.0.0.1`, `Kiểm tra DNS localhost`, `Kiểm tra cổng 8002 trên 127.0.0.1`, `Hãy đọc log sample và tóm tắt các lỗi chính`. Không dùng `lms.demo.local` như thiết bị thật. Chỉ thêm CIDR được phép vào allowlist. Không có công cụ đổi cấu hình thiết bị.

## Chế độ Docker Compose & HTTPS

Sinh cert trước một lần (`.venv\Scripts\python.exe -m infra.tls_demo.generate_certs`), sau đó chạy `docker compose --profile https up --build -d --wait` (chế độ `mock` mặc định) hoặc đặt `$env:NETOPS_MODE="real"; $env:LLM_MODE="gemini"; $env:MCP_ASGI_APP="services.mcp_tools.http_app:app"` để chạy thật qua HTTPS (`https://localhost:3443`). Xem thêm [README.md](../README.md) và [docs/13_DEMO_AND_QA_SCRIPT.md](13_DEMO_AND_QA_SCRIPT.md).

## Mode và hợp đồng

| Cấu hình | Nguồn dữ liệu |
|---|---|
| Frontend/Agent `mock` | Fixture độc lập |
| Frontend/Agent `connected` | Nối service fixture, vẫn mô phỏng |
| Frontend/Agent `real` | Gateway health phải là gemini; MCP SDK `/mcp`, từ chối kết quả tool giả |
| `LLM_MODE=gemini` | Cần key/model trong môi trường backend; thiếu cấu hình báo lỗi |

Runner chọn mode/URL nhất quán. MCP thật: `services.mcp_tools.http_app:app`; fixture: `services.mcp_tools.main:app`. Cả hai có `/health`. SDK 2.3.0 thực hiện initialize → list_tools → call_tool. Schema thật `contracts/lab_tool_schemas.json`; schema fixture giữ nguyên.

Gemini dùng HTTPS, xác minh chứng chỉ mặc định. Service nội bộ dùng HTTP loopback dành cho lab, không public Internet. TLS client/server riêng vẫn bắt buộc.

Tối đa 3 tool calls; retry HTTP provider tối đa 3 lần trước stream, không phát lại delta. Timeout plan 35s/answer 50s, HTTP 20s/connect 5s; Agent chờ Gateway 60s/MCP 15s, UI proxy 180s. `LLM_MAX_TOKENS` mặc định 1024, cap 4096 mỗi lời gọi. Usage SSE từ provider cho bước answer; số chưa có/chi phí là null. Sơ đồ/biểu đồ UI gắn nhãn minh họa; số đo thật chỉ lấy từ tool result.

## Kiểm thử

Dừng runner trước smoke test:

```powershell
.venv\Scripts\python.exe -m pytest tests services/mcp_tools/tests infra/tests -q
node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs
.venv\Scripts\python.exe scripts/smoke_test.py
.venv\Scripts\python.exe -m infra.integration.check_integration --mode starter-mock
.venv\Scripts\python.exe -m infra.security_check.scan_secrets
```

`tests/test_mcp_live.py` dùng HTTP MCP thật trên loopback. Phần tích hợp Frontend/Agent/Gateway của test dùng ASGI và provider giả; không phải chứng cứ Gemini thật.

Khi runner thật đang chạy:

```powershell
.venv\Scripts\python.exe -m infra.integration.check_integration --mode live --question 'Kiểm tra cổng 8002 trên 127.0.0.1'
```

T10 chỉ Pass khi có nhãn thật, ít nhất một tool thành công, câu trả lời và usage thật. Health riêng không chứng minh model sẵn sàng. Inspector: đã kiểm chứng `@modelcontextprotocol/inspector@2.17.0 --cli` cho cả hai kênh `stdio` và Streamable HTTP (`http://127.0.0.1:8002/mcp`), liệt kê đủ 4 tool và kiểm thử chặn đầu vào ngoài allowlist/injection; xem [labs/lab7_2/evidence/REPORT.md](../labs/lab7_2/evidence/REPORT.md). Trên giao diện web, sử dụng `GET /api/v1/status` và chip góc phải trên để quan sát trực tiếp chế độ `mock`/`real` và trạng thái 4 service.

## TLS và audit

```powershell
.venv\Scripts\python.exe -m infra.tls_demo.generate_certs
.venv\Scripts\python.exe -m infra.tls_demo.verify_tls_scenarios
```

Theo `infra/README.md` và `infra/docs/WIRESHARK_GUIDE.md` để bắt gói trước/sau mã hóa. Client xác minh CA/hostname; thử CA không tin cậy, hostname sai, cert hết hạn. Khóa sinh cục bộ đã gitignore. Audit MCP ghi JSON stderr: tool, tham số, thời gian và trạng thái; không ghi key/prompt.

Secret scanner kiểm tra mẫu trong working tree và tên file tracked, không chứng nhận mọi commit/ảnh/log đều sạch. Không commit `.env` hoặc khóa riêng.
