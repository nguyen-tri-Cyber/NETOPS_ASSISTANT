# Đối chiếu đề gốc Chương 7 với trạng thái hoàn thiện hiện tại

Cập nhật theo kết quả kiểm thử trên nhánh `PM_Tri`. Nguồn đối chiếu: [CHUONG_7_LAP_TRINH_MANG.md](CHUONG_7_LAP_TRINH_MANG.md), phần A (Case Study), B (Lab) và PL.3.7. Tổng hợp báo cáo đầy đủ tại [12_CHAPTER7_FINAL_REPORT.md](12_CHAPTER7_FINAL_REPORT.md).

Trạng thái: **Đã kiểm chứng** = có mã nguồn, phép chạy thật và minh chứng lưu trên repo; **Sẵn sàng (chưa thực hiện trên lớp)** = toàn bộ mã nguồn, tài liệu và kiểm thử kỹ thuật đã xong, chỉ chờ sinh viên trình diễn trước lớp.

## 1. Case Study: NetOps Assistant

| ID | Yêu cầu đề gốc | Trạng thái hiện tại | Bằng chứng / Ghi chú | Nhóm |
|---|---|---|---|---|
| CS-01 | Client, backend, LLM, MCP; xác định giao thức | **Đã kiểm chứng** | Luồng thật `Frontend → Agent → Gateway (gemini-3.5-flash-lite) → MCP (/mcp)` chạy qua `12/12` kịch bản E2E ([INTEGRATION_12_REPORT.md](../labs/case_study/evidence/INTEGRATION_12_REPORT.md)) và `GET /api/v1/status` trên UI | G1/G2/G4 |
| CS-02 | Ping, DNS, kiểm tra cổng với allowlist | **Đã kiểm chứng** | Đạt cả unit test, `test_mcp_live.py`, Inspector CLI, `E2E-01`–`E2E-04`, `E2E-06`, và Docker `iputils-ping` non-root | G3 |
| CS-03 | Công cụ đọc log thật qua MCP | **Đã kiểm chứng** | Cài đặt `read_log` (`services/mcp_tools/tools.py`, `lab_logs/`), chặn traversal/symlink, giới hạn 4096B/50 dòng, che secret (`tests/test_read_log_and_cost.py`, `E2E-05`, hiển thị trên tab `Tổng quan` UI) | G3/G4/G1 |
| CS-04 | Kiểm thử MCP Inspector | **Đã kiểm chứng** | Chạy `@modelcontextprotocol/inspector@2.17.0 --cli` cả `stdio` và `http` (`labs/lab7_2/evidence/`) | G3 |
| CS-05 | Backend LLM streaming, backoff, token limit | **Đã kiểm chứng** | Chạy Gemini thật + `test_gateway_provider.py` (retry `429`/`503`/timeout, không retry `401`, token cap 4096, không replay SSE) | G2/G4 |
| CS-06 | Ghi log chi phí; API key ở môi trường/kho bí mật | **Đã kiểm chứng** | Ghi log JSON usage `/v1/plan` & `/v1/answer`; tính `cost_usd` khi cấu hình đơn giá (`null` khi thiếu đơn giá), key đặt ở `.env` gitignored; UI hiển thị tokens/TTFT/latency/cost thật | G2/G1/G5 |
| CS-07 | Bảng phân tích rủi ro OWASP Top 10 for LLM | **Đã kiểm chứng** | Lập đầy đủ LLM01–LLM10 kèm biện pháp giảm thiểu, bằng chứng kiểm thử & rủi ro còn lại tại [12_CHAPTER7_FINAL_REPORT.md](12_CHAPTER7_FINAL_REPORT.md) | G5, các nhóm |
| CS-08 | Ít nhất 5 kịch bản prompt injection trực tiếp và gián tiếp qua log | **Đã kiểm chứng** | Bộ đánh giá nghiêm ngặt không false-positive (`labs/case_study/run_injection_eval.py`): **6/6 PASS** trên Gemini thật + MCP thật + **7/7 guard proofs** ([INJECTION_REPORT.md](../labs/case_study/evidence/INJECTION_REPORT.md)) và `tests/test_prompt_injection.py` | G4/G5/G3 |
| CS-09 | Không đổi cấu hình khi chưa có xác nhận người dùng | **Đã kiểm chứng** | Chỉ cung cấp 4 công cụ chỉ đọc; `validate_tool_plan` + MCP chặn toàn bộ tool/tham số ngoài danh sách | G3/G4 |
| CS-10 | TLS kênh client–backend | **Đã kiểm chứng** | Kiểm chứng `infra/https_proxy/https_sse_proxy.py` với `ca.crt`/`server.crt`, SSE `X-Accel-Buffering: no`, từ chối client không tin cậy CA (`E2E-10`, Docker HTTPS `13443`) | G1/G5 |
| CS-11 | Đóng gói Docker | **Đã kiểm chứng** | Đã sửa `infra/Dockerfile` (`COPY infra ./infra`, `COPY contracts ./contracts`, `iputils-ping`, non-root `appuser`), `.dockerignore`, `MCP_ALLOWED_HOSTS` và `compose.yaml`; kiểm chứng cả `mock` và `real` qua HTTPS tại [docker_verification.md](../labs/case_study/evidence/docker_verification.md) | G5 |
| CS-12 | Git, báo cáo, risk table, tài liệu, chuẩn bị demo/vấn đáp | **Sẵn sàng (chờ demo trên lớp)** | Hoàn tất tài liệu kiến trúc, sequence diagram, hướng dẫn 5 nhóm ([13_DEMO_AND_QA_SCRIPT.md](13_DEMO_AND_QA_SCRIPT.md)), khắc phục liên kết thiếu ảnh gốc `CHUONG_7_LAP_TRINH_MANG.md`; việc trình diễn thực tế trên lớp sẽ ghi nhận riêng sau buổi bảo vệ | Tất cả |

## 2. Lab 7.1 — API LLM có truyền luồng và thử lại

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L71-01 | Ứng dụng console gọi LLM, key từ môi trường | **Đã kiểm chứng** | `labs/lab7_1/llm_cli.py`, kiểm thử trong `tests/test_lab7_1.py` |
| L71-02 | Gửi non-stream, in kết quả và usage | **Đã kiểm chứng** | `labs/lab7_1/evidence/REPORT.md` (`1235.0 ms`, `38` in / `47` out) |
| L71-03 | Stream SSE, đo thời gian token đầu tiên và tổng thời gian | **Đã kiểm chứng** | `labs/lab7_1/evidence/REPORT.md` (`TTFT=953.0 ms`, `total=1125.0 ms`, `29` in / `89` out) |
| L71-04 | Server giả lập 429/503/timeout, backoff+jitter, Retry-After, không replay | **Đã kiểm chứng** | `labs/lab7_1/fault_server.py` + `tests/test_lab7_1.py` (`429→503→200`, `Timeout→200`, không retry `401`, không phát lại `partial_drop`) |
| L71-05 | Log token và ước tính chi phí mỗi yêu cầu | **Đã kiểm chứng** | Đối chiếu đơn giá chính thức `gemini-3.5-flash-lite` (Paid Tier `$0.30/1M` input, `$2.50/1M` output; Free Tier `$0`); trả `null` khi không cung cấp đơn giá |
| L71-06 | Mã nguồn, bảng số đo, AI_LOG; kiểm tra cả lịch sử Git | **Đã kiểm chứng** | `scan_secrets.py --scan-history`: `0` cảnh báo trên working tree và toàn bộ lịch sử Git |

## 3. Lab 7.2 — MCP server công cụ mạng

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L72-01 | Công cụ có mô tả và schema rõ ràng | **Đã kiểm chứng** | `services/mcp_tools/tool_schemas.json`, `contracts/lab_tool_schemas.json` |
| L72-02 | Allowlist, phân tích IP, không ghép shell | **Đã kiểm chứng** | `services/mcp_tools/tests/` + `tests/test_prompt_injection.py` |
| L72-03 | Chạy stdio với Inspector, lưu JSON-RPC | **Đã kiểm chứng** | `labs/lab7_2/evidence/stdio_trace.json` + `inspector_stdio_results.json` |
| L72-04 | Chuyển sang Streamable HTTP, quan sát HTTP & MCP headers, đối chiếu `2026-07-28` | **Đã kiểm chứng** | `labs/lab7_2/evidence/http_trace.json` + `inspector_http_results.json`; kiểm chứng cả `initialize()` (`2025-11-25`) và `discover()` (`supported_versions=[2026-07-28]`, gửi `mcp-protocol-version: 2026-07-28`, `mcp-method`, `mcp-name`) |
| L72-05 | Từ chối đích ngoài dải và chuỗi `;`, `&&`; ghi log | **Đã kiểm chứng** | Đạt trên cả `stdio` và `Streamable HTTP`, có audit log JSON stderr |

## 4. Lab 7.3 — TLS cho chat và kiểm tra an toàn

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L73-01 | CA, CSR, cert server có SAN; client tin cậy CA | **Đã kiểm chứng** | `infra/tls_demo/generate_certs.py` + trích xuất `openssl x509` trong [labs/lab7_3/evidence/REPORT.md](../labs/lab7_3/evidence/REPORT.md) |
| L73-02 | Bọc socket TLS tối thiểu 1.2, ưu tiên 1.3 | **Đã kiểm chứng** | Đàm phán `TLSv1.3` + `TLS_AES_256_GCM_SHA384` |
| L73-03 | Kiểm tra tên máy chủ; từ chối chứng chỉ sai | **Đã kiểm chứng** | Đạt cả 3 profile lỗi (`untrusted`, `wrong-host`, `expired`) |
| L73-04 | Wireshark trước/sau, không đọc được nội dung chat qua TLS | **Đã kiểm chứng** | Bắt gói thật `tshark.exe` trên `\Device\NPF_Loopback` ([loopback_tls_demo.pcapng](../labs/lab7_3/evidence/loopback_tls_demo.pcapng)) |
| L73-05 | Yêu cầu AI sửa lỗi cert, phân tích gợi ý tắt verification | **Đã kiểm chứng** | Ghi nhận thực tế `gemini-3.5-flash-lite` gợi ý `_create_unverified_context()`/`verify=False` và phân tích rủi ro MITM |
| L73-06 | Quét cả working tree và lịch sử commit | **Đã kiểm chứng** | `scan_secrets.py --scan-history`: `0` findings trên working tree và lịch sử Git |
