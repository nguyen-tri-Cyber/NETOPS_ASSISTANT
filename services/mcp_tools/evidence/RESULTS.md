# Kết quả bản tích hợp Nhóm 3

Ngày 30/11/2026. Thư mục module: services/mcp_tools/. Chỉ probe thật trên loopback được phép.

- Windows/Python 3.10.10, MCP SDK 2.3.0; môi trường test riêng đã cài cả requirements gốc và dependency MCP.
- 68 test MCP đạt trên bản đã đổi DNS(host), ToolResult chung và TCP data.open; có HTTP thật, custom path và stdio subprocess gọi ba tool.
- 6 unittest bộ khung mock chung đạt; không chỉnh sửa module nhóm khác.
- Inspector CLI 2.17.0/Node 24.22.1: list đúng ba tool; DNS localhost, Ping loopback, TCP mở/đóng đều đạt với simulated=false; IP ngoài allowlist/injection/port sai bị từ chối đúng. Các file inspector-*.json là kết quả bản monorepo này, không lấy từ dự án riêng cũ.
- Inspector dùng endpoint tạm http://127.0.0.1:8766/mcp; mặc định bàn giao là cổng 8002. Server tạm đã dừng.
- Chưa test Python 3.13, kết nối hai máy lab hoặc luồng UI → LLM thật → MCP thật. Agent hiện vẫn dùng mock cho tới khi Nhóm 4 đổi adapter; không báo toàn hệ thống đã tích hợp thật.
- Không sửa snapshot contracts/tool_schemas.json, shared/, scripts/, file dependency/README gốc. Schema thật nằm trong module/tool_schemas.json và do MCP list_tools công bố.

File pytest-final.txt và starter-unittest.txt lưu lượt test sau khi chép vào repo đích. pip check và smoke test bộ khung được ghi riêng nếu chạy thành công. Không đưa skill, .100x, .venv, cache hoặc .git của dự án riêng vào phần bàn giao.
