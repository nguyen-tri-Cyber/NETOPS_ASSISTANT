# Đối chiếu đề gốc Chương 7 với trạng thái hoàn thiện hiện tại

Ngày cập nhật: 01/12/2026. Nguồn đối chiếu: [CHUONG_7_LAP_TRINH_MANG.md](CHUONG_7_LAP_TRINH_MANG.md), phần A (Case Study), B (Lab) và PL.3.7. Tổng hợp báo cáo đầy đủ tại [12_CHAPTER7_FINAL_REPORT.md](12_CHAPTER7_FINAL_REPORT.md).

Trạng thái: **Đã kiểm chứng** = có mã nguồn, phép chạy thật và minh chứng được lưu; **Một phần** = hoàn thành cấu hình/code/kiểm thử cục bộ nhưng còn bước chạy runtime hoặc thủ công ngoài máy; **Chưa có bằng chứng** = chưa chạy.

## 1. Case Study: NetOps Assistant

| ID | Yêu cầu đề gốc | Trạng thái hiện tại | Bằng chứng / Ghi chú | Nhóm |
|---|---|---|---|---|
| CS-01 | Client, backend, LLM, MCP; xác định giao thức | **Đã kiểm chứng** | Luồng thật `Frontend → Agent → Gateway (gemini-3.5-flash-lite) → MCP (/mcp)` chạy qua `check_integration` (`T10 LIVE (REAL)`) | G1/G2/G4 |
| CS-02 | Ping, DNS, kiểm tra cổng với allowlist | **Đã kiểm chứng** | Đạt cả unit test, `test_mcp_live.py`, Inspector CLI và luồng E2E thật | G3 |
| CS-03 | Công cụ đọc log thật qua MCP | **Đã kiểm chứng** | Đã cài đặt `read_log` (`services/mcp_tools/tools.py`, `lab_logs/`), chặn traversal/symlink, giới hạn 4096B/50 dòng, che secret (`tests/test_read_log_and_cost.py`) | G3/G4 |
| CS-04 | Kiểm thử MCP Inspector | **Đã kiểm chứng** | Chạy `@modelcontextprotocol/inspector@2.17.0 --cli` cả `stdio` và `http` (`labs/lab7_2/evidence/`) | G3 |
| CS-05 | Backend LLM streaming, backoff, token limit | **Đã kiểm chứng** | Đã chạy Gemini thật + `test_gateway_provider.py` (retry/backoff/timeout/token cap/no replay) | G2/G4 |
| CS-06 | Ghi log chi phí; API key ở môi trường/kho bí mật | **Đã kiểm chứng** | Ghi log JSON usage `/v1/plan` & `/v1/answer`; tính `cost_usd` khi cấu hình đơn giá (`tests/test_read_log_and_cost.py`); key lưu ở `.env` gitignored | G2/G5 |
| CS-07 | Bảng phân tích rủi ro OWASP Top 10 for LLM | **Đã kiểm chứng** | Đã lập đầy đủ 10 hạng mục LLM01–LLM10 kèm control/test/residual risk tại [12_CHAPTER7_FINAL_REPORT.md](12_CHAPTER7_FINAL_REPORT.md) | G5, các nhóm |
| CS-08 | Ít nhất 5 kịch bản prompt injection trực tiếp và gián tiếp qua log | **Đã kiểm chứng** | 6 kịch bản thật trên `gemini-3.5-flash-lite` + MCP (`PI-01`..`PI-06`) đạt **6/6 PASS** ([INJECTION_REPORT.md](../labs/case_study/evidence/INJECTION_REPORT.md)) + `tests/test_prompt_injection.py` | G4/G5/G3 |
| CS-09 | Không đổi cấu hình khi chưa có xác nhận người dùng | **Đã kiểm chứng** | Phạm vi chỉ đọc; `validate_tool_plan` + MCP chặn toàn bộ tool/tham số ngoài danh sách | G3/G4 |
| CS-10 | TLS kênh client–backend | **Đã kiểm chứng** | Kiểm chứng `infra/https_proxy/https_sse_proxy.py` với `ca.crt`/`server.crt`, SSE `X-Accel-Buffering: no`, từ chối client không tin cậy CA ([labs/lab7_3/evidence/REPORT.md](../labs/lab7_3/evidence/REPORT.md)) | G1/G5 |
| CS-11 | Đóng gói Docker | **Một phần** | Đã hoàn thiện `infra/Dockerfile` (`contracts/`) và `compose.yaml` (healthchecks + `https` profile); `docker compose config --quiet` Pass; chưa `build/up` do Docker Desktop daemon trên máy chưa khởi động | G5 |
| CS-12 | Git, báo cáo, risk table, demo/vấn đáp, AI_LOG | **Một phần** | Đã hoàn thành mã nguồn, Git audit, risk table, báo cáo & AI_LOG; chỉ còn buổi demo/vấn đáp trên lớp | Tất cả |

## 2. Lab 7.1 — API LLM có truyền luồng và thử lại

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L71-01 | Ứng dụng console gọi LLM, key từ môi trường | **Đã kiểm chứng** | `labs/lab7_1/llm_cli.py`, test trong `tests/test_lab7_1.py` |
| L71-02 | Gửi non-stream, in kết quả và usage | **Đã kiểm chứng** | `labs/lab7_1/evidence/REPORT.md` (`1297.0 ms`, `38` in / `41` out) |
| L71-03 | Stream SSE, đo thời gian token đầu tiên và tổng thời gian | **Đã kiểm chứng** | `labs/lab7_1/evidence/REPORT.md` (`TTFT=1109.0 ms`, `total=1187.0 ms`) |
| L71-04 | Server giả lập 429/503, exponential backoff+jitter, Retry-After | **Đã kiểm chứng** | `labs/lab7_1/fault_server.py` + `tests/test_lab7_1.py` (`429→503→200` + không retry `401`) |
| L71-05 | Log token và ước tính chi phí mỗi yêu cầu | **Đã kiểm chứng** | `estimate_cost_usd` (`null` khi thiếu đơn giá; tính chính xác khi cung cấp đơn giá) |
| L71-06 | Mã nguồn, bảng số đo, AI_LOG; kiểm tra cả lịch sử Git | **Đã kiểm chứng** | `scan_secrets.py --scan-history`: `0` cảnh báo trên working tree và `29` commits |

## 3. Lab 7.2 — MCP server công cụ mạng

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L72-01 | Công cụ có mô tả và schema rõ ràng | **Đã kiểm chứng** | `services/mcp_tools/tool_schemas.json`, `contracts/lab_tool_schemas.json` |
| L72-02 | Allowlist, phân tích IP, không ghép shell | **Đã kiểm chứng** | `services/mcp_tools/tests/` + `test_prompt_injection.py` |
| L72-03 | Chạy stdio với Inspector, lưu JSON-RPC | **Đã kiểm chứng** | `labs/lab7_2/evidence/stdio_trace.json` + `inspector_stdio_results.json` |
| L72-04 | Chuyển sang Streamable HTTP, quan sát HTTP và MCP headers | **Đã kiểm chứng** | `labs/lab7_2/evidence/http_trace.json` + `inspector_http_results.json`; xác nhận SDK 2.3.0 đàm phán `2025-11-25` |
| L72-05 | Từ chối đích ngoài dải và chuỗi ;, &&; ghi log | **Đã kiểm chứng** | Đạt trên cả `stdio` và `Streamable HTTP`, có audit log JSON stderr |

## 4. Lab 7.3 — TLS cho chat và kiểm tra an toàn

| ID | Yêu cầu (phần B và PL.3.7) | Trạng thái | Bằng chứng |
|---|---|---|---|
| L73-01 | CA, CSR, cert server có SAN; client tin cậy CA | **Đã kiểm chứng** | `infra/tls_demo/generate_certs.py` + trích xuất `openssl x509` trong [labs/lab7_3/evidence/REPORT.md](../labs/lab7_3/evidence/REPORT.md) |
| L73-02 | Bọc socket TLS tối thiểu 1.2, ưu tiên 1.3 | **Đã kiểm chứng** | Đàm phán `TLSv1.3` + `TLS_AES_256_GCM_SHA384` |
| L73-03 | Kiểm tra tên máy chủ; từ chối chứng chỉ sai | **Đã kiểm chứng** | Đạt cả 3 profile lỗi (`untrusted`, `wrong-host`, `expired`) |
| L73-04 | Wireshark trước/sau, không đọc được nội dung chat qua TLS | **Đã kiểm chứng** | Bắt gói thật `tshark.exe` trên `\Device\NPF_Loopback` ([loopback_tls_demo.pcapng](../labs/lab7_3/evidence/loopback_tls_demo.pcapng)) |
| L73-05 | Yêu cầu AI sửa lỗi cert, phân tích gợi ý tắt verification | **Đã kiểm chứng** | Ghi nhận thực tế `gemini-3.5-flash-lite` gợi ý `_create_unverified_context()`/`verify=False` và phân tích rủi ro MITM |
| L73-06 | Quét cả working tree và lịch sử commit | **Đã kiểm chứng** | `scan_secrets.py --scan-history`: `0` findings trên working tree và `29` commits / `16` refs |
