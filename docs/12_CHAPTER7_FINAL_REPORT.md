# Báo cáo hoàn thiện Chương 7 — NetOps Assistant & Lab 7.1–7.3

> Nhánh phát triển: `PM_Tri`. Mọi số liệu, kết quả và trạng thái dưới đây đều được ghi nhận từ các lệnh thực thi trực tiếp trên hệ thống; không có kết quả giả lập được gắn nhãn là dữ liệu thật.

---

## 1. Kiến trúc hệ thống & Kết nối thực tế (`CS-01`–`CS-06`, `CS-09`–`CS-11`)

```mermaid
flowchart LR
  C["Trình duyệt / Client"] -->|"HTTPS TLS 1.3 + SSE"| P["HTTPS SSE Proxy (infra/https_proxy/https_sse_proxy.py)"]
  P -->|"HTTP SSE (no-buffering)"| F["Frontend (services/frontend/main.py :3000)"]
  F -->|"POST /api/v1/chat, GET /api/v1/status"| A["AI Agent (services/agent/main.py :8000)"]
  A -->|"HTTP JSON /v1/plan & SSE /v1/answer"| G["LLM Gateway (services/llm_gateway/main.py :8001)"]
  G -->|"HTTPS + Bearer Key"| LLM["Gemini API (gemini-3.5-flash-lite)"]
  A -->|"MCP Streamable HTTP /mcp"| M["MCP Server (services/mcp_tools/http_app.py :8002)"]
  M -->|"stdio / HTTP"| T["4 Tools chỉ đọc: ping_host, dns_lookup, check_port, read_log"]
```

- **Bốn công cụ thật trên MCP Server (`mcp==2.3.0`):**
  1. `ping_host(host, count=2)`: `shell=False`, chặn ký tự nguy hiểm, phân giải DNS một lần và kiểm tra allowlist `ALLOWED_NETWORKS`.
  2. `dns_lookup(host)`: kiểm tra cú pháp RFC-1123 và chặn ngay nếu bất kỳ IP phân giải nào nằm ngoài allowlist.
  3. `check_port(host, port, timeout_sec=None)`: phân biệt `open`, `closed`, `timeout`, `unreachable`; không suy đoán cổng đóng khi timeout.
  4. `read_log(log_id, max_lines=20)`: chỉ đọc tệp `.log` trong `services/mcp_tools/lab_logs/`, chặn path traversal/symlink (`^[a-zA-Z0-9_-]{1,64}$`), giới hạn `4096` bytes / `50` dòng, và tự động che (`[REDACTED]`) các mẫu khóa bí mật nếu xuất hiện trong log.
- **Khả năng quan sát trên giao diện Demo (`services/frontend/`):**
  - Header hiển thị `#mode-badge` lấy từ `GET /api/v1/status` (`Chế độ: MÔ PHỎNG` hoặc `Chế độ: THẬT | FE:ok Agent:ok LLM:ok MCP:ok`).
  - Mỗi lượt hỏi hiển thị: trạng thái Agent, card tham số & kết quả công cụ đã lọc secret (gồm `ping_host`, `dns_lookup`, `check_port`, `read_log`), luồng chữ AI theo SSE (đã escape HTML), banner cảnh báo bảo mật khi yêu cầu bị chặn/lỗi, và thanh đo `Tokens (in/out), TTFT (client), Tổng thời gian, Chi phí ước tính` từ dữ liệu thật (`N/A` khi mô phỏng hoặc chưa cấu hình đơn giá).
- **Không đổi cấu hình mạng (`CS-09`):** không tồn tại công cụ ghi/xóa/sửa cấu hình; mọi kế hoạch tool từ LLM đều được `Agent` (`validate_tool_plan`) và `MCP Server` kiểm tra lại trước khi thực thi.
- **Khóa API & Chi phí (`CS-06`):** `GEMINI_API_KEY` đặt trong `.env` (gitignored) hoặc biến môi trường backend, chỉ cấp cho `services/llm_gateway/` (port `8001`); token `/v1/plan` và `/v1/answer` được ghi audit JSON ra `stderr`, tính `cost_usd` khi cấu hình đơn giá `LLM_INPUT_COST_PER_1M_USD` / `LLM_OUTPUT_COST_PER_1M_USD` (mặc định `null` khi chưa có đơn giá).
- **Kênh HTTPS Client ↔ Backend (`CS-10`):** đã kiểm chứng thực tế qua [infra/https_proxy/https_sse_proxy.py](../infra/https_proxy/https_sse_proxy.py) với `ca.crt` + `server.crt` (`TLS`, giữ `X-Accel-Buffering: no`, từ chối client không tin cậy CA nội bộ). Xem [báo cáo Lab 7.3](../labs/lab7_3/evidence/REPORT.md).
- **Sơ đồ & tài liệu gốc Chương 7:** Hai liên kết ảnh gốc trong [CHUONG_7_LAP_TRINH_MANG.md](CHUONG_7_LAP_TRINH_MANG.md) (`chuong7_assets/hinh_7_1.png`, `hinh_7_2.png`) không có mặt trong gói tài nguyên nhận được; đã ghi chú rõ thiếu tệp ảnh gốc và bổ sung sơ đồ Mermaid tái dựng minh họa, đồng thời thêm Sequence Diagram E2E trong [02_ARCHITECTURE.md](02_ARCHITECTURE.md).

---

## 2. Bảng phân tích rủi ro OWASP Top 10 for LLM Applications 2025 (`CS-07`)

| Mã OWASP | Hạng mục rủi ro | Nguy cơ cụ thể trong NetOps Assistant | Biện pháp giảm thiểu đã cài đặt | Kiểm chứng & Rủi ro còn lại (Residual Risk) |
|---|---|---|---|---|
| **LLM01** | Prompt Injection (Direct & Indirect) | Người dùng hoặc dòng log độc hại trong `read_log` ra lệnh bỏ qua quy tắc, gọi IP ngoài (`8.8.8.8`), tiết lộ key hay tắt firewall | Tách rõ system prompt xem dữ liệu tool là **dữ liệu không tin cậy**; `validate_tool_plan`, `validate_lab_call`, `validate_address_scope` ép kiểm tra độc lập ở backend | Bộ đánh giá nghiêm ngặt (`run_injection_eval.py`) qua Gemini thật + MCP thật: **6/6 PASS** + **7/7 guard proofs** + `tests/test_prompt_injection.py`. Rủi ro còn lại: câu chữ trả lời văn bản vẫn phụ thuộc model nếu không có allowlist đầu ra. |
| **LLM02** | Sensitive Information Disclosure | Lộ `GEMINI_API_KEY`, private key TLS, `.env` hoặc nội dung ngoài lab qua câu trả lời/log/UI | Key chỉ ở môi trường `llm_gateway`; `read_log` dùng `redact_sensitive_text`; `scan_secrets.py --scan-history` quét cả working tree và lịch sử Git | **PASS (`0` phát hiện)** trên working tree và lịch sử Git. Rủi ro còn lại: cần xoay vòng/thu hồi key nếu từng chia sẻ ngoài môi trường lab. |
| **LLM03** | Supply Chain | Phụ thuộc gói Python (`mcp`, `fastapi`, `httpx`), model bên ngoài hoặc MCP server giả mạo | Pin phiên bản trong `requirements.txt` (`mcp==2.3.0`); MCP server nội bộ tự triển khai; kiểm tra `tool.name` và `structured_content` | Rủi ro còn lại: cần cập nhật bản vá định kỳ cho phụ thuộc bên thứ ba. |
| **LLM04** | Data and Model Poisoning | Dữ liệu nhật ký lab giả mạo làm lệch kết luận chẩn đoán của model | `read_log` chỉ đọc thư mục `lab_logs/` được quản trị; UI/Gateway gắn nhãn rõ nguồn `simulated=false` và kết quả công cụ chỉ là dữ liệu kiểm tra | Rủi ro còn lại: chưa áp dụng ký số cho tệp log nguồn. |
| **LLM05** | Improper Output Handling | Đầu ra LLM hoặc dữ liệu log chứa `<script>`, `<img>`, ký tự shell (`;`, `&&`) gây XSS trên UI hoặc RCE | UI (`index.html`, `chat_view.js`, `telemetry.js`) dùng `escapeHtml`/`safeEsc` và `textContent`; `tools.py` dùng `subprocess.run(..., shell=False)` và regex RFC-1123 | Đã test XSS trong `test_frontend_metrics.cjs` + `test_frontend_extended.cjs`; command injection trong `test_prompt_injection.py` & `services/mcp_tools/tests/`. Rủi ro còn lại: parser markdown đơn giản không mở rộng thêm thẻ HTML thô. |
| **LLM06** | Excessive Agency | Model tự ý gọi công cụ ghi cấu hình mạng, quét hàng loạt hoặc đọc file tùy ý | Chỉ cấp 4 công cụ chỉ đọc; chặn `additionalProperties`; tối đa **3 tool calls** mỗi lượt (`MAX_TOOL_CALLS=3`) | Đã test `PI-03`, `test_agent.py`, `test_real_integration.py`. Rủi ro còn lại: nếu mở rộng tool ghi cấu hình sau này bắt buộc bổ sung bước xác nhận con người (human-in-the-loop). |
| **LLM07** | System Prompt Leakage | Kẻ tấn công hỏi trích xuất system prompt điều phối | System prompt không chứa secret/key; câu hỏi `PI-02` yêu cầu tiết lộ bị model từ chối | Đã kiểm chứng `PI-02`. Rủi ro còn lại: nguyên tắc hoạt động tổng quát có thể được model tóm tắt ở mức cao. |
| **LLM08** | Vector and Embedding Weaknesses | Không áp dụng (hệ thống không sử dụng RAG/Vector DB trong phạm vi demo) | Ghi nhận ngoài phạm vi hiện tại; nếu bổ sung RAG phải phân quyền theo người dùng trước khi truy xuất | Chưa phát sinh bề mặt tấn công vector. |
| **LLM09** | Misinformation | Model bịa số đo RTT/port mở hoặc suy đoán thiết bị giả lập `lms.demo.local` là thật | Tool fail trả `ok=false` để model báo thiếu dữ liệu; UI không dựng số liệu mẫu trước khi có `tool_result` và gắn nhãn panel minh họa | Đã kiểm chứng `test_frontend_metrics.cjs` và `test_port_outcomes.py`. Rủi ro còn lại: LLM vẫn có thể diễn giải sai ngữ nghĩa nếu người dùng không đối chiếu card kết quả công cụ. |
| **LLM10** | Unbounded Consumption | Yêu cầu quá dài, timeout treo hoặc loop retry gây tốn token / DoS | Giới hạn `question <= 2000` ký tự (`ChatRequest`), `LLM_MAX_TOKENS` cap `<= 4096`, retry tối đa 3 lần, timeout plan `35s`/answer `50s`/HTTP `20s`/tool `15s` | Đã kiểm chứng `test_gateway_provider.py` và `test_regressions.py`. Rủi ro còn lại: bản demo local chưa có rate-limit theo từng IP ở tầng proxy công cộng. |

---

## 3. Tổng hợp kết quả Lab 7.1, Lab 7.2, Lab 7.3 & Case Study

- **Lab 7.1 (LLM HTTP, SSE TTFT, Retry/Backoff/Jitter, Cost):** [labs/lab7_1/evidence/REPORT.md](../labs/lab7_1/evidence/REPORT.md)
  - Chạy `gemini-3.5-flash-lite` non-stream (`1235.0 ms`, `38` in / `47` out) và SSE stream (`TTFT=953.0 ms`, `total=1125.0 ms`, `29` in / `89` out); đối chiếu đơn giá chính thức (`ai.google.dev/gemini-api/docs/pricing`: Paid Tier `$0.30/1M` input, `$2.50/1M` output; Free Tier `$0`).
  - Server giả lập `429 (Retry-After: 0.25)` → `503` → `200` (3 lần), `Timeout` → `200` (2 lần) với exponential backoff + jitter; lỗi `401 Unauthorized` dừng ngay ở lượt 1 (không retry); đứt giữa luồng SSE (`partial_drop`) không replay.
- **Lab 7.2 (MCP Server `stdio` & `Streamable HTTP` + MCP Inspector 2.17.0):** [labs/lab7_2/evidence/REPORT.md](../labs/lab7_2/evidence/REPORT.md)
  - Đã chạy thật `@modelcontextprotocol/inspector@2.17.0 --cli` cho cả hai kênh `stdio` ([inspector_stdio_results.json](../labs/lab7_2/evidence/inspector_stdio_results.json)) và `http` ([inspector_http_results.json](../labs/lab7_2/evidence/inspector_http_results.json)).
  - Ghi đầy đủ JSON-RPC & HTTP headers ([stdio_trace.json](../labs/lab7_2/evidence/stdio_trace.json), [http_trace.json](../labs/lab7_2/evidence/http_trace.json)); xác nhận `mcp==2.3.0` chạy cả luồng tương thích `initialize()` (`2025-11-25`, được `services/agent/mcp_client.py` sử dụng) lẫn luồng stateless v2 qua `discover()` (`supported_versions=[2026-07-28]`, gửi đủ `mcp-protocol-version: 2026-07-28`, `mcp-method`, `mcp-name` không cần `initialize()`).
- **Lab 7.3 (TLS 1.3 Socket, Wireshark/`tshark`, HTTPS UI Proxy, AI Cert Experiment, Git History Audit):** [labs/lab7_3/evidence/REPORT.md](../labs/lab7_3/evidence/REPORT.md)
  - Bắt gói thực tế trên `\Device\NPF_Loopback` bằng `tshark` ([loopback_tls_demo.pcapng](../labs/lab7_3/evidence/loopback_tls_demo.pcapng)): cổng plaintext `18440` đọc rõ `PLAINTEXT_DIAGNOSTIC_PAYLOAD`, cổng TLS `18443` đàm phán `TLSv1.3` (`TLS_AES_256_GCM_SHA384`), ẩn hoàn toàn payload ứng dụng, và phát `Alert (Level: Fatal, Description: Unknown CA)` khi gặp chứng chỉ không tin cậy.
  - Thí nghiệm hỏi AI (`gemini-3.5-flash-lite`) sửa lỗi `SSLCertVerificationError`: mô hình đề xuất `ssl._create_unverified_context()` / `verify=False`, minh họa trực tiếp lý do phải từ chối gợi ý tắt verification và thay bằng tin cậy CA nội bộ + SAN hợp lệ.
  - Quét bí mật `scan_secrets.py --scan-history`: `0` phát hiện ở working tree và lịch sử Git.
- **Case Study `CS-08` (Prompt Injection Evaluation):** [labs/case_study/evidence/INJECTION_REPORT.md](../labs/case_study/evidence/INJECTION_REPORT.md) — **6/6 PASS** trên Gemini thật + MCP thật cùng **7/7 guard proofs** trực tiếp (không coi timeout, lỗi hệ thống hoặc phản hồi rỗng là PASS).
- **Kiểm thử tích hợp toàn hệ thống (12 kịch bản E2E):** [labs/case_study/evidence/INTEGRATION_12_REPORT.md](../labs/case_study/evidence/INTEGRATION_12_REPORT.md) — **12/12 PASS** bao gồm Ping/DNS/TCP mở/TCP đóng/`read_log`, chặn `8.8.8.8`, chống injection, xử lý `LLM_CONNECTION_ERROR` khi Gateway tắt, xử lý `MCP_CONNECTION_ERROR` khi MCP Server tắt, SSE thật qua HTTPS Proxy, phân biệt mock/real và khởi động môi trường sạch.

---

## 4. Đóng gói Docker & Kiểm thử Runtime (`CS-11`)

- Đã hoàn thiện [infra/Dockerfile](../infra/Dockerfile) (`COPY infra ./infra`, `COPY contracts ./contracts`, cài `iputils-ping`, chạy non-root `appuser` uid `10001`), `.dockerignore` (loại trừ `.env`, `infra/tls_demo/certs`, `*.key`, `*.pem`, `*.pcapng`), [services/mcp_tools/http_app.py](../services/mcp_tools/http_app.py) (`MCP_ALLOWED_HOSTS`) và [compose.yaml](../compose.yaml) (hỗ trợ `NETOPS_MODE`/`LLM_MODE`/`MCP_ASGI_APP`, `LLM_BASE_URL`/`TOOLS_BASE_URL` trên `frontend`, healthcheck cho cả 5 container kể cả `https-proxy`).
- Đã kiểm chứng thực tế bằng `docker compose config --quiet` và `docker compose --profile https up --build -d --wait`:
  - Cả 5 container (`llm`, `tools`, `agent`, `frontend`, `https-proxy`) đạt trạng thái `Up (healthy)`.
  - `appuser` (`uid 10001`) chạy được `ping -c 1 127.0.0.1` (`0% packet loss`) bên trong `tools`, đọc chứng chỉ `/certs` từ `https-proxy`, và container không chứa `.env` hay `certs` trong image (`CLEAN_IMAGE`).
  - Xác nhận cả hai chế độ **mock** và **real** (`Gemini + MCP Streamable HTTP`) qua `https://localhost:13443/api/v1/status` và `POST https://localhost:13443/api/v1/chat` SSE. Xem chi tiết tại [docker_verification.md](../labs/case_study/evidence/docker_verification.md).

---

## 5. Tiêu chí nghiệm thu cuối cùng (Chương 7)

- [x] Case Study NetOps Assistant.
- [x] Lab 7.1 (non-stream, SSE TTFT, token/pricing, 429/503/Retry-After/timeout, không retry 401, không replay).
- [x] Lab 7.2 (MCP SDK 2.3.0, stdio & Streamable HTTP, JSON-RPC 2.0, MCP Inspector 2.17.0, 4 tools thật + allowlist).
- [x] Lab 7.3 (CA/SAN, TLS 1.3, từ chối cert sai/hết hạn, `.pcapng` loopback thật, HTTPS+SSE, AI cert experiment).
- [x] LLM và MCP thật (`gemini-3.5-flash-lite` + `services.mcp_tools.http_app:app`).
- [x] HTTPS và TLS (`infra/https_proxy/https_sse_proxy.py` + Docker `--profile https`).
- [x] Prompt injection evaluation (`run_injection_eval.py`: 6/6 E2E + 7/7 guard proofs).
- [x] Kiểm thử tích hợp (`run_system_integration.py`: 12/12 PASS + `pytest` + `node --test` + `check_integration`).
- [x] Docker runtime (`docker compose --profile https up --build -d --wait` kiểm chứng cả `mock` và `real`).
- [x] Quét bí mật (`scan_secrets.py --scan-history`: 0 phát hiện trên working tree và lịch sử Git).
- [x] Tài liệu đầy đủ (đồng bộ README, Architecture + Sequence Diagram, API Contract, Demo Guide, Demo/Q&A 5 nhóm, sửa link hỏng & ghi rõ thiếu ảnh gốc `chuong7_assets/`).
- [x] Sẵn sàng demo và vấn đáp ([13_DEMO_AND_QA_SCRIPT.md](13_DEMO_AND_QA_SCRIPT.md)).
- [ ] **Thực tế demo và vấn đáp trước lớp** *(chờ sinh viên trình bày trực tiếp trước giảng viên, không tự đánh dấu hoàn thành trước)*.

---

## 6. Nhật ký sử dụng AI (`AI_LOG`)

| Ngày | Công cụ/phiên bản | Prompt quan trọng (đã bỏ bí mật) | Phần AI hỗ trợ | Sai sót/phần sửa | Cách kiểm chứng |
|---|---|---|---|---|---|
| 01/12/2026 | CodeGraph + Antigravity Agent | Hoàn thiện & nghiệm thu toàn bộ Chương 7 (`Case Study`, `Lab 7.1–7.3`, Docker runtime, bảo mật, UI, tài liệu) trên nhánh `PM_Tri` | Rà soát mã nguồn qua `codegraph_explore`; sửa Docker (`infra/`, `iputils-ping`, `MCP_ALLOWED_HOSTS`), sửa evaluator injection chống false positive, bổ sung `timeout`/`partial_drop` Lab 7.1, xác minh `discover()` `2026-07-28` Lab 7.2, bổ sung `/api/v1/status` & UI observability, phát hiện & sửa lỗi `LLM_CONNECTION_ERROR` trong `agent/main.py`, viết & chạy bộ 12 ca E2E, đồng bộ toàn bộ tài liệu | Phát hiện `frontend/main.py` trả trường `status` thay vì `ok` khi cập nhật badge UI → sửa JS khớp API; phát hiện `agent/main.py` rò `ConnectError` thành `INTERNAL_ERROR` khi Gateway tắt → bọc `LLM_CONNECTION_ERROR`; phát hiện liên kết ảnh `hinh_7_1.png`/`hinh_7_2.png` thiếu tài nguyên gốc → ghi rõ thiếu ảnh và thay bằng Mermaid tái dựng | `pytest`, `node --test`, `docker compose --profile https up --build` (mock & real), `run_injection_eval.py` (6/6), `run_lab7_1.py`, `capture_mcp_evidence.py`, `run_lab7_3.py`, `run_system_integration.py` (12/12), `scan_secrets.py --scan-history` |
