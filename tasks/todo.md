# Hoàn thiện demo 01/12/2026

- [x] Đối chiếu origin/fork; review và merge lịch sử còn thiếu, không rewrite.
  Xác nhận: ancestry và diff từng branch.
- [x] Giữ mock/connected; bổ sung real dùng Gemini và MCP SDK /mcp.
  Xác nhận: tests chặn mock trong real, validate tham số và SSE lỗi.
- [x] Gateway dùng schema ba công cụ lab, retry/timeout hữu hạn, usage và token cap.
  Xác nhận: provider giả lập lỗi, stream dở dang và tool calls; không tính là Gemini thật.
- [x] Runner khởi động bốn service, kiểm tra MCP thật trên loopback và luồng chung.
  Xác nhận: integration tự động, unit tests, TLS/cert và secret scan.
- [x] README, API/Architecture và bảng Case Study/Lab/Acceptance có trạng thái có bằng chứng.
  Xác nhận: ghi thiếu API key, Inspector, Wireshark hoặc đề gốc nếu chưa có.

Thứ tự phụ thuộc: kiểm kê → schema/MCP client → runner → tích hợp → báo cáo.
Phạm vi đã được người dùng giao: hoàn thiện demo hiện tại, không thêm DB/auth/cloud.

Kết quả: xem docs/09_INTEGRATION_REPORT.md. MVP code và kiểm thử hoàn tất;
Gemini thật, Inspector, Wireshark chưa nghiệm thu. Đề gốc đã được người dùng cung cấp sau lượt MVP; xem docs/11_CHAPTER7_REQUIREMENTS.md.

## Phần còn lại theo đề gốc Chương 7

- [x] G2: console non-stream/stream, TTFT/tổng thời gian, usage từng request và chi phí (hỗ trợ đơn giá qua env, `null` khi chưa cấu hình); server HTTP giả lập 429/503/Retry-After (`labs/lab7_1/`).
- [x] G2/G4: luồng Gemini thật → MCP thật → UI (`check_integration --mode live`, không chứa key).
- [x] G3/G4: `read_log` thật giới hạn trong `services/mcp_tools/lab_logs/`, schema và bảo vệ đường dẫn/kích thước/redaction.
- [x] G3: Inspector 2.17.0 `stdio` & `Streamable HTTP`, JSON-RPC và MCP headers; xác nhận `mcp==2.3.0` đàm phán `2025-11-25` so với `2026-07-28` (`labs/lab7_2/`).
- [x] G4/G5: risk table OWASP Top 10 for LLM, 6 kịch bản prompt injection trực tiếp & gián tiếp qua log (`labs/case_study/`, `tests/test_prompt_injection.py`).
- [x] G1/G5 (TLS HTTPS): kiểm chứng SSE qua HTTPS proxy (`infra/https_proxy/https_sse_proxy.py`); cập nhật `infra/Dockerfile` & `compose.yaml` (`docker compose config --quiet` Pass).
- [ ] G5 (Docker runtime): chạy `docker compose --profile https up --build` (hiện Docker Desktop Engine chưa bật trên máy).
- [x] G5: TLS 1.3 socket, bắt gói `tshark` loopback trước/sau (`loopback_tls_demo.pcapng`), phân tích gợi ý AI sửa cert (`labs/lab7_3/`).
- [x] G5: secret scan working tree + toàn bộ lịch sử Git (`scan_secrets.py --scan-history`); tổng hợp báo cáo `docs/12_CHAPTER7_FINAL_REPORT.md`.
- [ ] Tất cả: demo & vấn đáp trước lớp.
