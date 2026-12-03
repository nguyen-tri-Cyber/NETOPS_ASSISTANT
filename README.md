# NetOps Assistant

Sản phẩm quản trị và giám sát mạng: đăng nhập/phân quyền, thiết bị, kiểm tra mạng thật,
sự cố, lịch sử đo, thông báo và trợ lý AI Zoho QuickML hoặc Gemini.

## Chạy trên máy này

Mở Docker Desktop rồi chạy trong thư mục dự án:

```powershell
docker compose up -d --build --wait
```

Mở **http://localhost:8010**. Tài khoản có trong `.env`:
`NETOPS_ADMIN_USERNAME` và `NETOPS_ADMIN_PASSWORD`.
Cấu hình hiện tại đã được giữ lại trong `.env`; không cần tạo lại database.

Chỉ có một cấu hình mặc định: `compose.yaml`, project `netops-product`, cổng 8010.
Không chạy `run_demo.py` hoặc thêm một stack demo. Máy VMware/VirtualBox là mục tiêu
được giám sát từ sản phẩm này, không phải một bản ứng dụng khác.

```powershell
docker compose ps
docker compose logs --tail 80 monitor-api agent llm
docker compose stop
# Chạy lại, không build nếu mã nguồn không thay đổi:
docker compose up -d --wait
```

## Cài trên máy chủ mới

Có thể dùng gói `dist/netops-assistant-docker.zip`: giải nén rồi mở thư mục
`netops-assistant`. Xem [START_HERE.md](START_HERE.md) để thiết lập lần đầu.
Gói chứa mã nguồn, giao diện, Dockerfile, Compose và migration; Docker tự build image,
cài thư viện và khởi động cả tám dịch vụ bằng lệnh ở trên. Máy chạy chỉ cần Docker,
không cần cài Python, Node.js hay PostgreSQL riêng.

Cần Docker Engine/Desktop với Compose v2, Internet tới nhà cung cấp AI và kết nối tới thiết bị.
Copy `.env.example` thành `.env`, điền mật khẩu database, tài khoản admin (mật khẩu >=12 ký tự),
hai token nội bộ ngẫu nhiên, thông tin Zoho/Gemini và CIDR mạng được phép.
Sinh từng token bằng `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Sau đó chạy cùng lệnh Compose ở trên.

- [Triển khai, HTTPS và backup](docs/DEPLOYMENT.md)
- [Demo với VMware/VirtualBox](docs/VM_DEMO.md)
- [Thiết lập Zoho QuickML và OAuth](docs/ZOHO_QUICKML.md)
- [Dữ liệu và kết quả kiểm chứng vận hành](docs/READINESS.md)
- [Hội thoại và model Zoho](docs/CHAT.md)

## Các dịch vụ

| Thành phần | Vai trò |
| --- | --- |
| monitor-api | Portal và API, cổng 8010 duy nhất được mở trên host |
| agent | Điều phối AI, yêu cầu token nội bộ |
| llm | Zoho/Gemini, OAuth và thống kê token |
| tools | MCP công cụ mạng chỉ đọc |
| monitor-mcp | MCP đọc bằng chứng đo từ database |
| monitor-worker | Giám sát định kỳ |
| monitor-notify | Xử lý hàng đợi thông báo |
| monitor-db | PostgreSQL, dữ liệu bền vững |

Bảy dịch vụ Python dùng chung **một image `netops-product:latest`**;
PostgreSQL dùng `postgres:17-alpine`. Tám container là các tiến trình riêng của cùng sản phẩm,
không phải tám bản thử nghiệm. Database không mở cổng ra ngoài.

## Dữ liệu và kiểm thử

Database đang dùng: volume `netops-product_monitor_pgdata`. Không chạy `docker compose down -v`
hoặc xóa volume này nếu muốn giữ dữ liệu. Bản sao trước khi dọn ở `backups/` và bị Git bỏ qua.
`data/device-logs/` chỉ chứa log vận hành được bạn cho phép đọc; không kèm dữ liệu demo.

Các test dùng database/fixture tạm, không được đóng gói trong image và không tạo stack Docker riêng:

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/test_portal_core.cjs tests/test_portal_request.cjs tests/test_portal_chat.cjs tests/test_chat_conversation.cjs
```

Các thư mục lab Docker, API/giao diện mock, báo cáo lịch sử và cách chạy demo cũ đã loại bỏ.
Máy VMware/VirtualBox và Docker thuộc dự án khác không bị tác động.
