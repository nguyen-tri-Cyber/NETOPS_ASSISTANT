# Nhật ký Sử dụng AI (AI Usage Log) - Nhóm 4 (AI Agent Service)

Tài liệu này ghi nhận quá trình ứng dụng công cụ AI hỗ trợ thiết kế, tái cấu trúc mã nguồn, viết kiểm thử tự động và biên soạn tài liệu cho dịch vụ **AI Agent (`services/agent/`)**.

| Ngày | Thành viên | Công việc thực hiện | Nội dung Prompt / Yêu cầu chính | Kết quả AI tạo ra & Cách nhóm kiểm chứng, chỉnh sửa |
| :--- | :--- | :--- | :--- | :--- |
| 30/11 | TV 6 (Đ. Khoa) | Phân tích bộ khung `main.py` & API Contract | Đọc hiểu `services/agent/main.py` và `contracts/agent.openapi.json` để xác định luồng SSE và biến môi trường. | Xác định chính xác biến `AGENT_MODE`, các schema trong `shared/contracts.py` và đề xuất tách nhỏ module để tránh xung đột Git. |
| 30/11 | TV 6 (Đ. Khoa) | Tái cấu trúc code (`llm_client`, `tool_handler`, `mcp_client`, `main`) | Tách logic từ `main.py` gốc thành 4 file độc lập, bổ sung kiểm tra whitelist và phân tách lỗi timeout. | Code chạy ổn định trên Uvicorn (`localhost:8000/docs`), giữ nguyên 100% chuẩn API Contract và SSE headers. |
| 30/11 | TV 6 (Đ. Khoa) | Xây dựng bộ kiểm thử tự động (`tests/test_agent.py`) | Viết unit test bằng `pytest` kiểm tra `/health`, lỗi validation 422, chế độ `local`, chặn tool lạ và luồng `connected`. | Đã chỉnh sửa lại cấu trúc `ToolCall` và `ToolResult` trong file test cho khớp với `Literal` và `extra='forbid'` của `shared/contracts.py`. Chạy `pytest` đạt **5/5 PASSED**. |
| 30/11 | TV 6 (Đ. Khoa) | Soạn tài liệu vận hành & Kịch bản Demo | Tạo hướng dẫn cài đặt service Nhóm 4 và bộ 5 câu hỏi mẫu bám sát 4 công cụ `ping_host`, `dns_lookup`, `check_port`, `read_log`. | Hoàn thiện tài liệu trong thư mục `docs/` để phục vụ quá trình tích hợp liên nhóm và thuyết trình bảo vệ. |