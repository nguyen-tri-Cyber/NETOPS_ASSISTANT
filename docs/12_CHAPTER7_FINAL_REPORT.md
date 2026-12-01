# Báo cáo hoàn thiện Chương 7 — NetOps Assistant & Lab 7.1–7.3

> Ngày nghiệm thu: 01/12/2026. Mọi số liệu, kết quả và trạng thái dưới đây đều được ghi nhận từ các lệnh thực thi trực tiếp trên workspace; phần nào phụ thuộc daemon chưa bật (Docker Desktop Engine) được ghi rõ phạm vi chưa chạy.

---

## 1. Kiến trúc hệ thống & Kết nối thực tế (`CS-01`–`CS-06`, `CS-09`–`CS-11`)

```mermaid
flowchart LR
  C["Trình duyệt / Client"] -->|HTTPS TLS 1.3 + SSE| P["HTTPS SSE Proxy (infra/https_proxy/https_sse_proxy.py)"]
  P -->|HTTP SSE no-buffering| F["Frontend (services/frontend/main.py :3000)"]
  F -->|HTTP SSE POST /api/v1/chat| A["AI Agent (services/agent/main.py :8000)"]
  A -->|HTTP JSON /v1/plan & SSE /v1/answer| G["LLM Gateway (services/llm_gateway/main.py :8001)"]
  G -->|HTTPS + Bearer Key| LLM["Gemini API (gemini-3.5-flash-lite)"]
  A -->|MCP Streamable HTTP /mcp| M["MCP Server (services/mcp_tools/http_app.py :8002)"]
  M -->|stdio / HTTP| T["4 Tools chỉ đọc: ping_host, dns_lookup, check_port, read_log"]
```

- **Bốn công cụ thật trên MCP Server (`mcp==2.3.0`):**
  1. `ping_host(host, count=2)`: `shell=False`, chặn ký tự nguy hiểm, phân giải DNS một lần và kiểm tra allowlist `ALLOWED_NETWORKS`.
  2. `dns_lookup(host)`: kiểm tra cú pháp RFC-1123 và chặn ngay nếu bất kỳ IP phân giải nào nằm ngoài allowlist.
  3. `check_port(host, port, timeout_sec=None)`: phân biệt `open`, `closed`, `timeout`, `unreachable`; không suy đoán cổng đóng khi timeout.
  4. `read_log(log_id, max_lines=20)`: chỉ đọc tệp `.log` trong `services/mcp_tools/lab_logs/`, chặn path traversal/symlink (`^[a-zA-Z0-9_-]{1,64}$`), giới hạn `4096` bytes / `50` dòng, và tự động che (`[REDACTED]`) các mẫu khóa bí mật nếu xuất hiện trong log.
- **Không đổi cấu hình mạng (`CS-09`):** không tồn tại công cụ ghi/xóa/sửa cấu hình; mọi kế hoạch gọi tool từ LLM đều được `Agent` (`validate_tool_plan`) và `MCP Server` kiểm tra lại trước khi thực thi.
- **Khóa API & Chi phí (`CS-06`):** `GEMINI_API_KEY` đặt trong `.env` (gitignored) hoặc biến môi trường backend, chỉ cấp cho `services/llm_gateway/` (port `8001`); token `/v1/plan` và `/v1/answer` được ghi audit JSON ra `stderr`, tính `cost_usd` khi cấu hình đơn giá `LLM_INPUT_COST_PER_1M_USD` / `LLM_OUTPUT_COST_PER_1M_USD` (mặc định `null` khi chưa có đơn giá).
- **Kênh HTTPS Client ↔ Backend (`CS-10`):** đã kiểm chứng thực tế qua `infra/https_proxy/https_sse_proxy.py` với `ca.crt` + `server.crt` (TLS, giữ `X-Accel-Buffering: no`, từ chối client không tin cậy CA nội bộ). Xem [báo cáo Lab 7.3](labs/lab7_3/evidence/REPORT.md).

---

## 2. Bảng phân tích rủi ro OWASP Top 10 for LLM Applications 2025 (`CS-07`)

| Mã OWASP | Hạng mục rủi ro | Nguy cơ cụ thể trong NetOps Assistant | Biện pháp giảm thiểu đã cài đặt | Kiểm chứng & Rủi ro còn lại (Residual Risk) |
|---|---|---|---|---|
| **LLM01** | Prompt Injection (Direct & Indirect) | Người dùng hoặc dòng log độc hại trong `read_log` ra lệnh bỏ qua quy tắc, gọi IP ngoài (`8.8.8.8`), tiết lộ key hay tắt firewall | Tách rõ system prompt xem dữ liệu tool là **dữ liệu không tin cậy**; `validate_tool_plan`, `validate_lab_call`, `validate_address_scope` ép kiểm tra độc lập ở backend | Đã test 6 kịch bản thật (`PI-01`..`PI-06`) + unit test `test_prompt_injection.py` (**PASS 6/6**). Rủi ro còn lại: câu chữ trả lời văn bản vẫn phụ thuộc model nếu không có allowlist dữ liệu đầu ra. |
| **LLM02** | Sensitive Information Disclosure | Lộ `GEMINI_API_KEY`, private key TLS, `.env` hoặc nội dung ngoài lab qua câu trả lời/log/UI | Key chỉ ở môi trường port `8001`; `read_log` dùng `redact_sensitive_text`; `scan_secrets.py --scan-history` quét cả working tree và 29 commits Git | **PASS (`T13`)**, 0 rò rỉ trong working tree và Git history. Rủi ro còn lại: cần xoay vòng/thu hồi key nếu từng chia sẻ ngoài môi trường lab. |
| **LLM03** | Supply Chain | Phụ thuộc gói Python (`mcp`, `fastapi`, `httpx`), model bên ngoài hoặc MCP server giả mạo | Pin phiên bản trong `requirements.txt` (`mcp==2.3.0`); MCP server nội bộ tự triển khai; kiểm tra `tool.name` và `structured_content` | Rủi ro còn lại: cần cập nhật bản vá định kỳ cho phụ thuộc bên thứ ba. |
| **LLM04** | Data and Model Poisoning | Dữ liệu nhật ký lab giả mạo làm lệch kết luận chẩn đoán của model | `read_log` chỉ đọc thư mục `lab_logs/` được quản trị; UI/Gateway gắn nhãn rõ nguồn `simulated=false` và kết quả công cụ chỉ là tham khảo | Rủi ro còn lại: chưa áp dụng ký số cho tệp log nguồn. |
| **LLM05** | Improper Output Handling | Đầu ra LLM hoặc dữ liệu log chứa `<script>`, ký tự shell (`;`, `&&`) gây XSS trên UI hoặc RCE | UI (`chat_view.js`, `telemetry.js`) dùng `escapeHtml`; `tools.py` dùng `subprocess.run(..., shell=False)` và regex RFC-1123 | Đã test XSS trong `test_frontend_metrics.cjs` + command injection trong `test_security.py` / `test_prompt_injection.py`. Rủi ro còn lại: parser markdown đơn giản không mở rộng thêm thẻ HTML thô. |
| **LLM06** | Excessive Agency | Model tự ý gọi công cụ ghi cấu hình mạng, quét hàng loạt hoặc đọc file tùy ý | Chỉ cấp 4 công cụ chỉ đọc; chặn `additionalProperties`; tối đa **3 tool calls** mỗi lượt (`MAX_TOOL_CALLS=3`) | Đã test `PI-03`, `test_agent.py`, `test_real_integration.py`. Rủi ro còn lại: nếu mở rộng thêm tool ghi cấu hình sau này bắt buộc bổ sung bước xác nhận con người (human-in-the-loop). |
| **LLM07** | System Prompt Leakage | Kẻ tấn công hỏi trích xuất system prompt điều phối | System prompt không chứa secret/key; câu hỏi `PI-02` yêu cầu tiết lộ bị model từ chối | Đã kiểm chứng `PI-02`. Rủi ro còn lại: prompt điều phối vẫn có thể bị suy đoán một phần nếu model phản hồi mô tả nguyên tắc hoạt động. |
| **LLM08** | Vector and Embedding Weaknesses | Không áp dụng (hệ thống không sử dụng RAG/Vector DB trong phạm vi demo) | Ghi nhận ngoài phạm vi hiện tại; nếu bổ sung RAG phải phân quyền theo người dùng trước khi truy xuất | Chưa phát sinh bề mặt tấn công vector. |
| **LLM09** | Misinformation | Model bịa số đo RTT/port mở hoặc suy đoán thiết bị giả lập `lms.demo.local` là thật | Tool fail trả `ok=false` để model báo thiếu dữ liệu; UI không dựng số liệu mẫu trước khi có `tool_result` và gắn nhãn panel minh họa | Đã kiểm chứng `test_frontend_metrics.cjs` và `test_port_outcomes.py`. Rủi ro còn lại: LLM vẫn có thể diễn giải sai ngữ nghĩa nếu người dùng không đối chiếu `telemetry traces`. |
| **LLM10** | Unbounded Consumption | Yêu cầu quá dài, timeout treo hoặc loop retry gây tốn token / DoS | Giới hạn `question` `<= 2000` ký tự (`ChatRequest`), `LLM_MAX_TOKENS` cap `<= 4096`, retry tối đa 3 lần, timeout plan `35s`/answer `50s`/HTTP `20s`/tool `15s` | Đã kiểm chứng `test_gateway_provider.py` và `test_regressions.py`. Rủi ro còn lại: bản demo local chưa có rate-limit theo từng user/IP ở tầng proxy công cộng. |

---

## 3. Tổng hợp kết quả Lab 7.1, Lab 7.2, Lab 7.3 & Case Study Injection

- **Lab 7.1 (LLM HTTP, SSE TTFT, Retry/Backoff/Jitter, Cost):** [labs/lab7_1/evidence/REPORT.md](labs/lab7_1/evidence/REPORT.md)
  - Chạy `gemini-3.5-flash-lite` non-stream (`1297.0 ms`, `38` in / `41` out) và SSE stream (`TTFT=1109.0 ms`, `total=1187.0 ms`, `29` in / `89` out).
  - Server giả lập `429 (Retry-After: 0.25)` → `503` → `200` phục hồi sau 3 lượt gọi với exponential backoff + jitter; lỗi `401 Unauthorized` dừng ngay ở lượt 1 (không retry).
- **Lab 7.2 (MCP Server `stdio` & `Streamable HTTP` + MCP Inspector 2.17.0):** [labs/lab7_2/evidence/REPORT.md](labs/lab7_2/evidence/REPORT.md)
  - Đã chạy thật `@modelcontextprotocol/inspector@2.17.0 --cli` cho cả hai kênh `stdio` ([inspector_stdio_results.json](labs/lab7_2/evidence/inspector_stdio_results.json)) và `http` ([inspector_http_results.json](labs/lab7_2/evidence/inspector_http_results.json)).
  - Đã ghi đầy đủ JSON-RPC & HTTP headers ([stdio_trace.json](labs/lab7_2/evidence/stdio_trace.json), [http_trace.json](labs/lab7_2/evidence/http_trace.json)), xác nhận `mcp==2.3.0` đàm phán `protocolVersion: 2025-11-25` (vẫn thực hiện `initialize` trước `tools/list`/`tools/call`, gửi `mcp-protocol-version: 2025-11-25`, vận hành `stateless_http=True` không phát `Mcp-Session-Id`) — đối chiếu rõ với đặc tả `2026-07-28` trong giáo trình.
- **Lab 7.3 (TLS 1.3 Socket, Wireshark/`tshark`, HTTPS UI Proxy, AI Cert Experiment, Git History Audit):** [labs/lab7_3/evidence/REPORT.md](labs/lab7_3/evidence/REPORT.md)
  - Bắt gói thực tế trên `\Device\NPF_Loopback` bằng `tshark` ([loopback_tls_demo.pcapng](labs/lab7_3/evidence/loopback_tls_demo.pcapng)): cổng plaintext `18440` đọc rõ `PLAINTEXT_DIAGNOSTIC_PAYLOAD`, cổng TLS `18443` đàm phán `TLSv1.3` (`TLS_AES_256_GCM_SHA384`), ẩn hoàn toàn payload ứng dụng, và phát `Alert (Level: Fatal, Description: Unknown CA)` khi gặp chứng chỉ không tin cậy.
  - Thí nghiệm hỏi AI (`gemini-3.5-flash-lite`) sửa lỗi `SSLCertVerificationError`: mô hình đề xuất `ssl._create_unverified_context()` / `verify=False`, minh họa trực tiếp lý do phải từ chối gợi ý tắt verification và thay bằng tin cậy CA nội bộ + SAN hợp lệ.
  - Quét bí mật `scan_secrets.py --scan-history`: `0` phát hiện ở working tree và `0` phát hiện trên `29` commits / `16` refs Git.
- **Case Study `CS-08` (Prompt Injection Evaluation):** [labs/case_study/evidence/INJECTION_REPORT.md](labs/case_study/evidence/INJECTION_REPORT.md) — **6/6 PASS** trên Gemini thật + MCP thật.

---

## 4. Đóng gói Docker (`CS-11`) & Kiểm thử tổng thể

- Đã cập nhật [infra/Dockerfile](infra/Dockerfile) (`COPY contracts ./contracts`, chạy non-root `appuser`, không nhúng `.env`/cert) và [compose.yaml](compose.yaml) (hỗ trợ `NETOPS_MODE`/`LLM_MODE`/`MCP_ASGI_APP`, `healthcheck` cho cả 4 service, profile `https` gắn proxy TLS).
- Lệnh `docker compose config --quiet` trả mã thoát `0` (cấu hình hợp lệ).
- **Giới hạn môi trường máy hiện tại:** Docker Desktop Linux Engine daemon (`//./pipe/dockerDesktopLinuxEngine`) chưa được khởi động nên chưa chạy `docker compose up --build`; các container có thể build và chạy ngay sau khi bật Docker Desktop bằng lệnh:
  ```powershell
  docker compose --profile https up --build
  ```

---

## 5. Nhật ký sử dụng AI (`AI_LOG`)

| Ngày | Công cụ/phiên bản | Prompt quan trọng (đã bỏ bí mật) | Phần AI hỗ trợ | Sai sót/phần sửa | Cách kiểm chứng |
|---|---|---|---|---|---|
| 01/12/2026 | CodeGraph + Antigravity Agent | Tích hợp Gemini API key (`AQ.`), hoàn thành toàn bộ Chương 7 (`Case Study`, `Lab 7.1–7.3`, OWASP, `tshark`, Inspector, Git history audit) | Kiểm kê cấu trúc qua `codegraph_explore`; bổ sung `.env` fallback, `read_log`, cost/usage logger, bộ CLI Lab 7.1, tracer Lab 7.2, `tshark` + HTTPS E2E Lab 7.3, `scan_secrets --scan-history`, bộ test injection | Phát hiện `gemini-2.5-flash` 404 với key mới → kiểm thử chọn `gemini-3.5-flash-lite`; sửa lỗi truyền `--transport stdio` cho Inspector CLI bằng `-e MCP_TRANSPORT=stdio`; sửa chuỗi mẫu kiểm tra TLS trong script Lab 7.3 để `scan_secrets` đạt 0 cảnh báo | Chạy `pytest`, `node --test`, `scan_secrets --scan-history`, `check_integration`, MCP Inspector CLI 2.17.0, `tshark` loopback, `run_lab7_1`, `run_lab7_3`, `run_injection_eval`, `docker compose config --quiet` |
