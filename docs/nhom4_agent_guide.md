# Tài liệu Kỹ thuật & Vận hành Dịch vụ AI Agent (Nhóm 4)

## 1. Tổng quan kiến trúc module (`services/agent/`)
Dịch vụ AI Agent đóng vai trò bộ điều phối trung tâm (Orchestrator) giữa Giao diện người dùng (Nhóm 1), LLM Gateway (Nhóm 2) và MCP Tool Server (Nhóm 3):

* `services/agent/main.py`: Cung cấp API `GET /health` và `POST /api/v1/chat` (trả về luồng Server-Sent Events - SSE), điều phối tuần tự qua 4 bước từ lúc nhận câu hỏi đến khi hoàn tất câu trả lời.
* `services/agent/llm_client.py`: Gửi yêu cầu lập kế hoạch tới `POST /v1/plan` và đọc luồng sinh câu trả lời từ `POST /v1/answer` của LLM Gateway, xử lý tách biệt lỗi timeout/ngắt luồng.
* `services/agent/tool_handler.py`: Lớp bảo mật kiểm tra danh sách công cụ được phép (`ALLOWED_TOOLS`) và giới hạn số vòng lặp gọi tool tối đa (`MAX_TOOL_CALLS = 5`).
* `services/agent/mcp_client.py`: Giao tiếp với MCP Server qua giao thức JSON-RPC 2.0 (`tools/call`), xác thực định dạng `ToolResult` theo chuẩn `shared/contracts.py`.
* `tests/test_agent.py`: Bộ kiểm thử tự động (`pytest`) bao phủ 5 kịch bản từ kiểm tra schema đến chặn công cụ trái phép và luồng tích hợp toàn phần.

---

## 2. Hướng dẫn cài đặt & Chạy độc lập

### Bước 1: Kích hoạt môi trường ảo & Cài đặt thư viện
```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pytest