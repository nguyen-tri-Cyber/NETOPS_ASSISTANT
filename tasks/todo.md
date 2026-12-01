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
Gemini thật, Inspector, Wireshark chưa nghiệm thu. Đề gốc Lab do người dùng cung cấp sau.
