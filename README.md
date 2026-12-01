# NetOps Assistant — demo tích hợp Chương 7

**Cập nhật 01/12/2026:** đọc [hướng dẫn demo hiện hành](docs/10_DEMO_GUIDE.md) và [báo cáo nghiệm thu](docs/09_INTEGRATION_REPORT.md). Có đường chạy Gemini + MCP SDK thật. Python 3.12+; cài `requirements-dev.txt`. Phần starter bên dưới được giữ để tham khảo chế độ mock.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe scripts/run_demo.py
# Khi Gemini key/model đã đặt trong môi trường backend:
.venv\Scripts\python.exe scripts/run_demo.py --mode real
```

Mở http://127.0.0.1:3000. MCP thật đã kiểm chứng Ping/DNS/TCP loopback; Gemini thật, Inspector và Wireshark **chưa kiểm chứng** trong lượt này.

Bộ khung giao việc cho 5 nhóm, thực hiện từ **30/11 đến 04/12/2026**. Mục tiêu là hiểu công nghệ, thực hành và ghép một demo chung.

**Bắt đầu tại [Checklist giao leader](docs/00_HANDOFF_CHECKLIST.md).** Đây là phạm vi giao việc hiện hành; các yêu cầu mở rộng không phải điều kiện nghiệm thu mặc định.

## Trạng thái bộ khung

- Có 4 service tham khảo, giao diện HTML/CSS/JavaScript, fixture độc lập và kiểm thử kết nối.
- Mặc định runner dùng **MÔ PHỎNG**. `--mode real` dùng Gateway Gemini và MCP Streamable HTTP thật.
- `/mock/rpc` là JSON-RPC giả lập, **chưa phải MCP Server chuẩn**.
- MCP SDK và bài TLS đã có code/kiểm thử; Gemini thật, Inspector và Wireshark cần bổ sung bằng chứng.
- Không yêu cầu React, database, đăng nhập, CI/CD, cloud hoặc Docker/HTTPS cho sản phẩm chung. Docker Compose có sẵn để tham khảo.
- Chỉ chạy trên máy cá nhân/môi trường lab được phép; không public bộ khung ra Internet.

## Chạy nhanh trên Windows

Mở PowerShell **tại thư mục chứa README này** (thư mục gốc repo). Chuẩn bị Python 3.13 và các cổng 3000, 8000, 8001, 8002 còn trống.

Nếu lấy từ GitHub:

```powershell
git clone https://github.com/nguyen-tri-Cyber/NETOPS_ASSISTANT.git
Set-Location NETOPS_ASSISTANT
```

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts/run_demo.py
```

Nếu lệnh `py -3.13` không tìm thấy Python, cài/chọn đúng Python 3.13 trước. Nếu dùng trực tiếp executable Python 3.13, có thể thay `py -3.13` bằng đường dẫn executable đó.

Mở http://127.0.0.1:3000 và thử hỏi về LMS, DNS hoặc cổng 443. Không cần API Key. Ctrl+C dừng các service. Dừng demo trước khi chạy smoke test để tránh trùng cổng.

Linux/macOS: dùng `python3.13 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, rồi `.venv/bin/python scripts/run_demo.py`.

## Các lệnh kiểm tra

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe scripts/smoke_test.py
```

Kiểm thử JavaScript bổ sung dành cho người sửa UI (cần Node.js có hỗ trợ `node --test`; chạy demo không cần Node.js):

```powershell
node --test tests/test_frontend_stream.cjs
```

Các kiểm tra này xác minh **bộ khung mock**, không xác nhận đã hoàn thành LLM/MCP/TLS thật. Xem [báo cáo xác minh](docs/08_VERIFICATION_REPORT.md) để biết môi trường đã chạy và giới hạn.

## Chạy từng nhóm độc lập

Chạy từ thư mục gốc, với môi trường Python đã cài requirements:

| Nhóm | Lệnh | Địa chỉ |
|---|---|---|
| 1 | `python -m uvicorn services.frontend.main:app --port 3000` | http://127.0.0.1:3000 |
| 2 | `python -m uvicorn services.llm_gateway.main:app --port 8001` | http://127.0.0.1:8001/docs |
| 3 | `python -m uvicorn services.mcp_tools.main:app --port 8002` | http://127.0.0.1:8002/docs |
| 4 | `python -m uvicorn services.agent.main:app --port 8000` | http://127.0.0.1:8000/docs |
| 5 | Dùng snapshot bộ khung để thử kết nối; thực hành TLS riêng trong `infra/` | Theo README của nhóm |

Windows có thể thay `python` bằng `.venv\Scripts\python.exe`. Nhóm 1 và 4 mặc định dùng fixture nội bộ, không cần service nhóm khác.

### Chế độ chạy

- `mock`: Frontend/Agent tự trả fixture độc lập.
- `connected`: Frontend → Agent → Gateway mock + Tools mock qua HTTP. **Connected không có nghĩa là dữ liệu thật.**
- Bộ khung chỉ hỗ trợ hai giá trị trên. Mode khác, kể cả `real`, làm service báo lỗi khi khởi động; không âm thầm chuyển sang mock.
- `scripts/run_demo.py` tự đặt các mode và URL để chạy 4 service kết nối. Chạy riêng từng service dùng biến môi trường PowerShell nếu cần.
- `.env.example` là mẫu tham khảo. Khi chạy `--mode real` (hoặc `LLM_MODE=gemini`), runner và Gateway đọc bổ sung tệp `.env` cục bộ (gitignored) nếu terminal chưa đặt biến; không commit `.env`.

## Tài liệu và ownership

| Đường dẫn | Nội dung / phụ trách |
|---|---|
| `docs/00_HANDOFF_CHECKLIST.md` | Bảng giao việc và tiêu chí hoàn thành hiện hành |
| `docs/01_SRS.md` | Phạm vi demo tối thiểu |
| `docs/02_ARCHITECTURE.md` | Luồng dữ liệu, ranh giới nhóm |
| `docs/03_API_CONTRACT.md` | API/SSE, ToolResult và cách chuyển sang MCP |
| `docs/04_TASK_ASSIGNMENT.md` | Bảng task để leader phân công |
| `docs/05_DEVELOPMENT_GUIDELINES.md` | Git, AI_LOG, báo cáo |
| `docs/06_ACCEPTANCE.md` | Ca nghiệm thu, minh chứng |
| `docs/07_PM_KICKOFF.md` | Điều kiện bắt đầu, lịch 5 ngày |
| `services/frontend/` | Nhóm 1 |
| `services/llm_gateway/` | Nhóm 2 |
| `services/mcp_tools/` | Nhóm 3 |
| `services/agent/` | Nhóm 4 |
| `infra/`, `compose.yaml` | Nhóm 5; Compose là phần tùy chọn |
| `shared/`, `contracts/`, `scripts/`, test chung | PM điều phối thay đổi liên nhóm |

Fixture vẫn giữ `read_log` để tham khảo và tương thích snapshot cũ; **ba công cụ bắt buộc chỉ là Ping, DNS Lookup, Check Port**. Khi kết nối thật, G2/G3/G4 thống nhất danh sách chỉ gồm công cụ đã triển khai. Đề bài gốc của giảng viên, nếu có yêu cầu bổ sung, cần được PM xác nhận và cập nhật phạm vi công khai.

