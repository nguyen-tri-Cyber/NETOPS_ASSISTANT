# AI_LOG – Nhóm 3

| Ngày | Công cụ | Yêu cầu | Hỗ trợ/sửa | Kiểm chứng |
|---|---|---|---|---|
| 30/11/2026 | Antigravity (người dùng cung cấp bản có sẵn), Codex | MCP thật với Ping/DNS/TCP và kiểm soát mạng | Codex review, sửa DNS blocking/timeout, validate strict, allowlist loopback, Windows Ping unreachable; thêm test | 68 test dự án riêng đạt; Inspector CLI/web đã chạy trên loopback |
| 30/11/2026 | Codex | Chỉ gộp/up phần Nhóm 3 vào nhánh nhom3/mcp-server | Giữ main.py mock; thêm server thật; DNS nhận host; structuredContent dùng shared.ToolResult, simulated=false; TCP data.open; cổng mặc định 8002; không sửa contract chung/nhóm khác | 68 test MCP bản tích hợp và 6 test mock chung đạt trước khi chép; xem evidence/RESULTS.md cho lượt cuối |

Giới hạn: máy hiện có Python 3.10.10, chưa test Python 3.13; chưa xác minh hai máy hoặc demo xuyên suốt LLM thật. Chỉ kiểm tra mạng thật trên loopback; không gửi secret vào mã/minh chứng. Review trước đó có agent cùng model, không gọi là review khác model hoặc hoàn tất toàn pipeline 100x.
