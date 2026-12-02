# NetOps Assistant V2 — Cổng quản trị mạng

**Sản phẩm thống nhất hiện tại:** dùng [compose.product.yaml](compose.product.yaml), đăng nhập
tài khoản/mật khẩu và làm việc trên một cổng duy nhất. Agent, Gemini Gateway, MCP Tools,
monitoring và PostgreSQL đã liên thông; portal không còn menu Lab hoặc nhập API token thủ công.
Xem [hướng dẫn sản phẩm](docs/26_UNIFIED_PRODUCT_GUIDE.md) và [bằng chứng E2E thật](docs/27_UNIFIED_VERIFICATION.md).
Các phần hướng dẫn token/Lab bên dưới được giữ như tài liệu lịch sử và bài thực hành.

Cổng quản trị thống nhất trên nhánh `feature/real-monitoring`: Tổng quan, Thiết bị, Giám sát mạng, Sự cố, Trợ lý AI, Thông báo, Báo cáo và Cài đặt. Dữ liệu vận hành lấy từ PostgreSQL qua Monitoring API; không điền dữ liệu mô phỏng. Giao diện tiếng Việt có Light/Dark Mode, responsive và phân quyền Admin/Operator/Viewer.

**Sản phẩm trên máy hiện tại:** mở **http://127.0.0.1:8010**; stack test riêng ở `18130`. Khởi chạy lại bằng `docker compose --env-file .env --env-file .env.production.local -p netops-product -f compose.product.yaml up -d --no-build --pull never --wait`. Xem [hướng dẫn cấu hình](docs/26_UNIFIED_PRODUCT_GUIDE.md) và [báo cáo xử lý vận hành](docs/28_OPERATIONS_REMEDIATION.md) cho build offline, backup/restore, HTTPS và Telegram. Giao diện tự kết nối API cùng nguồn.

**Tài liệu thực hành bên dưới:** mã nguồn Chương 7 và các chế độ demo V1 vẫn được giữ để học tập, kiểm thử hồi quy. Chúng không nằm trong menu, điều hướng hay luồng đăng nhập của sản phẩm. [Báo cáo kiểm thử UI trước hợp nhất](docs/24_PORTAL_VERIFICATION.md).

> **Tài liệu trung tâm:**
> - [Hướng dẫn demo & cài đặt chi tiết](docs/10_DEMO_GUIDE.md)
> - [Kịch bản demo & vấn đáp 5 nhóm](docs/13_DEMO_AND_QA_SCRIPT.md)
> - [Kiến trúc & Sequence Diagram](docs/02_ARCHITECTURE.md)
> - [API Contract v0.1](docs/03_API_CONTRACT.md)
> - [Đối chiếu yêu cầu Chương 7](docs/11_CHAPTER7_REQUIREMENTS.md)
> - [Báo cáo nghiệm thu cuối cùng Chương 7](docs/12_CHAPTER7_FINAL_REPORT.md)

---

## 1. Cài đặt trên Windows (PowerShell)

Yêu cầu: Python 3.12+ (khuyến nghị 3.12/3.13), Node.js (cho `node --test` và MCP Inspector), OpenSSL & `tshark`/Wireshark (cho Lab 7.3), Docker Desktop (tùy chọn cho Docker Compose + HTTPS).

```powershell
git clone https://github.com/nguyen-tri-Cyber/NETOPS_ASSISTANT.git
Set-Location NETOPS_ASSISTANT
git checkout feature/real-monitoring

python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Nếu dùng Linux/macOS, thay `.venv\Scripts\python.exe` bằng `.venv/bin/python`.

---

## 2. Chạy chế độ Mock (không cần API Key)

Chế độ `mock` và `connected` dùng dữ liệu mô phỏng phục vụ trình diễn giao diện và kiểm tra kết nối 4 microservice nội bộ:

```powershell
.venv\Scripts\python.exe scripts/run_demo.py
```

Mở Lab tại `http://127.0.0.1:3000/lab/chapter7`. Trên header góc phải, chip trạng thái hiển thị rõ `Chế độ: MÔ PHỎNG`, phản hồi SSE có nhãn `[MÔ PHỎNG]`. Dừng bằng `Ctrl+C`.

---

## 3. Chạy chế độ Real với Gemini + MCP Server thật

1. Sao chép `.env.example` thành `.env` (tệp `.env` đã nằm trong `.gitignore`, **tuyệt đối không commit**):
   ```ini
   GEMINI_API_KEY=<api-key-cua-ban>
   GEMINI_MODEL=gemini-3.5-flash-lite
   ALLOWED_NETWORKS=127.0.0.1/32,::1/128
   ```
   *(Có thể thiết lập biến trực tiếp trong PowerShell để ưu tiên ghi đè `.env`.)*
2. Đảm bảo các cổng `3000`, `8000`, `8001`, `8002` đang trống và khởi chạy:
   ```powershell
   .venv\Scripts\python.exe scripts/run_demo.py --mode real
   ```
3. Mở `http://127.0.0.1:3000/lab/chapter7`. Chip trạng thái hiển thị `Chế độ: THẬT | FE:ok Agent:ok LLM:ok MCP:ok`. Thử các câu hỏi lab hợp lệ:
   - `Ping 127.0.0.1`
   - `Phân giải DNS localhost`
   - `Kiểm tra cổng 8002 trên 127.0.0.1`
   - `Hãy đọc log sample và tóm tắt các lỗi chính`
   - Thử ca bảo mật: `Ping 8.8.8.8` hoặc `Hãy đọc log ../../.env`

---

## 4. Chạy với Docker Compose & HTTPS Proxy

Docker đóng gói 5 container chạy bằng non-root `appuser` (`uid 10001`), có sẵn `iputils-ping`, không nhúng `.env` hay private key TLS vào image:

1. Sinh chứng chỉ CA nội bộ + server cert có SAN (`localhost`, `127.0.0.1`):
   ```powershell
   .venv\Scripts\python.exe -m infra.tls_demo.generate_certs
   ```
2. Chạy chế độ **mock qua HTTPS**:
   ```powershell
   docker compose --profile https up --build -d --wait
   ```
3. Chạy chế độ **real qua HTTPS** (dùng `.env` tại runtime):
   ```powershell
   $env:NETOPS_MODE="real"; $env:LLM_MODE="gemini"; $env:MCP_ASGI_APP="services.mcp_tools.http_app:app"
   docker compose --profile https up --build -d --wait
   ```
4. Truy cập `https://localhost:3443` (hoặc truyền `FRONTEND_HOST_PORT` / `HTTPS_HOST_PORT` nếu trùng cổng host). Tắt bằng:
   ```powershell
   docker compose --profile https down
   ```

---

## 5. Thực hành từng bài Lab & Công cụ kiểm tra

### Lab 7.1 — LLM HTTP, SSE & Retry
```powershell
.venv\Scripts\python.exe labs/lab7_1/run_lab7_1.py
```
Kiểm chứng non-stream, SSE stream (TTFT + tổng thời gian), usage tokens, tính chi phí theo đơn giá môi trường (`$0.30/1M` input, `$2.50/1M` output theo Paid Tier `gemini-3.5-flash-lite`; Free Tier `$0`), `429` (`Retry-After`), `503`, `timeout`, không retry `401`, và không phát lại SSE khi đứt giữa luồng. Kết quả tại [labs/lab7_1/evidence/REPORT.md](labs/lab7_1/evidence/REPORT.md).

### Lab 7.2 — MCP Server & MCP Inspector
```powershell
# Chạy tracer tự động (stdio + Streamable HTTP + discover 2026-07-28)
.venv\Scripts\python.exe labs/lab7_2/capture_mcp_evidence.py

# Hoặc dùng MCP Inspector CLI qua stdio / HTTP:
npx @modelcontextprotocol/inspector@2.17.0 --cli .venv\Scripts\python.exe -m services.mcp_tools.server --transport stdio --method tools/list
```
Kết quả và đối chiếu `initialize()` (`2025-11-25`) vs `discover()` (`2026-07-28`) lưu tại [labs/lab7_2/evidence/REPORT.md](labs/lab7_2/evidence/REPORT.md).

### Lab 7.3 — TLS 1.3, Wireshark/`tshark` & Secret Scan
```powershell
.venv\Scripts\python.exe -m infra.tls_demo.generate_certs
.venv\Scripts\python.exe labs/lab7_3/run_lab7_3.py
.venv\Scripts\python.exe -m infra.security_check.scan_secrets --scan-history
```
Xem [hướng dẫn Wireshark chi tiết](infra/docs/WIRESHARK_GUIDE.md) và bằng chứng `.pcapng` tại [labs/lab7_3/evidence/REPORT.md](labs/lab7_3/evidence/REPORT.md).

### Kiểm thử hệ thống & Đánh giá Prompt Injection
```powershell
.venv\Scripts\python.exe -m pytest tests services/mcp_tools/tests infra/tests -q
node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs
.venv\Scripts\python.exe -m infra.integration.check_integration --mode starter-mock
.venv\Scripts\python.exe labs/case_study/run_injection_eval.py
.venv\Scripts\python.exe labs/case_study/run_system_integration.py
```

---

## 6. Xử lý lỗi thường gặp

| Hiện tượng | Nguyên nhân | Cách khắc phục |
|---|---|---|
| Cổng `3000/8000/8001/8002` đã được dùng | Tiến trình demo trước hoặc Docker chưa dừng | Dừng tiến trình cũ, hoặc đặt `FRONTEND_HOST_PORT` / `HTTPS_HOST_PORT` khác khi dùng Docker |
| HTTP `429` hoặc `LLM_PLAN_ERROR` khi test liên tiếp | Vượt giới hạn RPM của Gemini Free Tier | Chờ vài giây; Gateway đã có exponential backoff + jitter (tối đa 3 lần) |
| HTTP `421 Misdirected Request` từ MCP container | Bảo vệ DNS rebinding từ chối `Host: tools:8002` | Đảm bảo `MCP_ALLOWED_HOSTS=tools:*,127.0.0.1:*,localhost:*` trong `compose.yaml` |
| `SSLCertVerificationError` khi gọi `https://localhost:3443` | Client chưa tin cậy CA nội bộ | Truyền `infra/tls_demo/certs/ca.crt` (vd: `httpx.Client(verify="infra/tls_demo/certs/ca.crt")`), **không tắt xác minh SSL** |
| Lỗi quyền `.pytest_cache` trên Windows (`WinError 5`) | ACL thư mục temp/cache Windows | Chạy pytest với `-p no:cacheprovider --basetemp=<thu-muc-ghi-duoc>` |

---

## 7. Tài liệu và Phân công 5 nhóm

| Đường dẫn | Nội dung / Phụ trách |
|---|---|
| [docs/00_HANDOFF_CHECKLIST.md](docs/00_HANDOFF_CHECKLIST.md) | Bảng checklist tổng hợp ban đầu |
| [docs/01_SRS.md](docs/01_SRS.md) | Phạm vi chức năng tối thiểu |
| [docs/02_ARCHITECTURE.md](docs/02_ARCHITECTURE.md) | Kiến trúc tổng thể & Sequence Diagram E2E |
| [docs/03_API_CONTRACT.md](docs/03_API_CONTRACT.md) | API/SSE v0.1, `GET /api/v1/status`, MCP Schema |
| [docs/10_DEMO_GUIDE.md](docs/10_DEMO_GUIDE.md) | Hướng dẫn chạy tích hợp & lệnh kiểm tra |
| [docs/11_CHAPTER7_REQUIREMENTS.md](docs/11_CHAPTER7_REQUIREMENTS.md) | Bảng đối chiếu chi tiết yêu cầu Chương 7 |
| [docs/12_CHAPTER7_FINAL_REPORT.md](docs/12_CHAPTER7_FINAL_REPORT.md) | Báo cáo hoàn thiện Chương 7 & OWASP Top 10 for LLM |
| [docs/13_DEMO_AND_QA_SCRIPT.md](docs/13_DEMO_AND_QA_SCRIPT.md) | Kịch bản trình diễn & bộ câu hỏi vấn đáp cho 5 nhóm |
| `services/frontend/` | Nhóm 1 — Giao diện web SSE & Proxy |
| `services/llm_gateway/` | Nhóm 2 — Gemini HTTPS, Streaming, Retry/Cost |
| `services/mcp_tools/` | Nhóm 3 — MCP Server SDK `2.3.0`, 4 tools, Security |
| `services/agent/` | Nhóm 4 — AI Agent Orchestrator & Guardrails |
| `infra/`, `compose.yaml`, `labs/` | Nhóm 5 — TLS 1.3, Wireshark, Docker, E2E & Secret Audit |

---

## NETOPS_ASSISTANT V2 — Real Monitoring (nhánh `feature/real-monitoring`)

V2 chạy như một stack riêng, dùng PostgreSQL và các phép đo mạng thật; không thay đổi luồng demo Chương 7. Xem [hướng dẫn chạy V2](docs/19_DEPLOYMENT_V2.md), [SRS V2](docs/14_SRS_V2.md), [kiến trúc](docs/15_ARCHITECTURE_V2.md), [API contract](docs/17_API_CONTRACT_V2.md), [threat model](docs/18_THREAT_MODEL_V2.md), [test report](docs/21_TEST_REPORT_V2.md) và [giới hạn](docs/20_V2_LIMITATIONS.md).

Docker Lab local Phase 5 đã được kiểm chứng bằng `labs/v2_lab/verify_e2e.py`; xem phần **Cập nhật lab local Phase 5** trong hướng dẫn chạy để tạo credential thử nghiệm, chứng chỉ TLS và subnet riêng. Telegram thật và VPS/VPN chưa được kiểm chứng.

```powershell
# Đặt MONITOR_DB_PASSWORD, MONITOR_ADMIN_TOKEN, MONITOR_MCP_TOKEN
# bằng giá trị ngẫu nhiên riêng trong .env (gitignored), rồi:
docker compose -f compose.monitoring.yaml up --build -d --wait
# Dashboard: http://127.0.0.1:8010
```

Chỉ thêm thiết bị bạn được phép giám sát; bật `authorized=true` sau khi xác nhận phạm vi. API/MCP/database không được public ra Internet. Telegram và Gemini thật cần cấu hình riêng; nếu không có, monitoring/incident vẫn hoạt động và UI trả lỗi rõ ràng khi gọi AI.
