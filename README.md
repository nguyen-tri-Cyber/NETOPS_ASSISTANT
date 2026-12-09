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
Hai dịch vụ ChatGPT cũng đã nằm trong file này; `docker compose down` dừng và xóa
toàn bộ 10 container. Máy này đã giữ cấu hình tunnel và key cũ, không cần nhập lại.
Quản trị viên thêm/sửa website ngay tại **Dịch vụ & Website** trên portal, chọn phạm vi
**Website công khai trên Internet** rồi lưu; không cần sửa `.env` hoặc khởi động lại dịch vụ.
Các website đang giám sát được lưu trong database. Docker vận hành portal, database và worker.

Quản lý mục tiêu nay chia thành **Hạ tầng mạng** (Router, Switch, Firewall, máy chủ,
máy ảo) và **Dịch vụ & Website** (Website, API, Database, DNS, SSH, TLS).
Chọn **Thêm mục tiêu**, khai báo loại rồi cấu hình phép đo và phạm vi kết nối.
Loại mục tiêu độc lập với HTTP(S)/TCP/ICMP và quyền kết nối network/public_web.
Dashboard, sự cố, thông báo và AI dùng được bộ lọc theo phân hệ.
Xem [hợp đồng, migration và kiểm chứng](docs/TARGET_MANAGEMENT.md).

Router/Switch có nút **SNMP** trong Hạ tầng mạng để cấu hình v3 authPriv/v2c,
xem interface, băng thông và MAC/VLAN từ phép đo thực. Cần chuẩn bị secret phía
server và kết nối mạng quản trị; xem [hướng dẫn SNMP](docs/SNMP_MONITORING.md)
và [kết quả kiểm chứng](docs/SNMP_VERIFICATION.md).

**Network Discovery & Device Inventory** cho phép admin cấu hình dải IPv4 được phép,
khám phá theo lịch bằng ICMP/PTR và bằng chứng SNMP ARP/MAC, giữ lịch sử IP/MAC,
đọc dữ liệu qua AI/MCP và xác nhận hàng loạt trước khi cấp quyền Monitoring.
Không tạo scope hoặc dữ liệu mẫu trong production. Xem
[hướng dẫn discovery](docs/NETWORK_DISCOVERY.md) và
[báo cáo kiểm thử / file thay đổi](docs/NETWORK_DISCOVERY_VERIFICATION.md).

```powershell
docker compose ps
docker compose logs --tail 80 monitor-api agent llm
docker compose stop
# Dừng và xóa toàn bộ container, giữ dữ liệu:
docker compose down
# Chạy lại, không build nếu mã nguồn không thay đổi:
docker compose up -d --wait
```

## Cài trên máy chủ mới

Có thể dùng gói `dist/netops-assistant-docker.zip`: giải nén rồi mở thư mục
`netops-assistant`. Xem [START_HERE.md](START_HERE.md) để thiết lập lần đầu.
Gói chứa mã nguồn, giao diện, Dockerfile, Compose và migration; Docker tự build image,
cài thư viện và khởi động cả mười dịch vụ bằng lệnh ở trên. Máy chạy chỉ cần Docker,
không cần cài Python, Node.js hay PostgreSQL riêng.

Cần Docker Engine/Desktop với Compose v2, Internet tới nhà cung cấp AI và kết nối tới thiết bị.
Copy `.env.example` thành `.env`, điền mật khẩu database, tài khoản admin (mật khẩu >=12 ký tự),
hai token nội bộ ngẫu nhiên, thông tin Zoho/Gemini và CIDR mạng được phép.
Sinh từng token bằng `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Trước lần chạy đầu, thiết lập tunnel và các file key theo
[hướng dẫn ChatGPT MCP](docs/CHATGPT_MCP.md#chạy-trên-windows), rồi chạy cùng lệnh Compose ở trên.

- [Triển khai, HTTPS và backup](docs/DEPLOYMENT.md)
- [Cấu hình ba website đang giám sát](deploy/monitoring-targets.json)
- [Quản trị website qua giao diện](docs/WEBSITE_MANAGEMENT.md)
- [Giám sát phòng máy: sử dụng và kiểm thử tại trường](docs/LAB_MONITORING_OPERATIONS.md)
- [Thiết lập Zoho QuickML và OAuth](docs/ZOHO_QUICKML.md)
- [Dữ liệu và kết quả kiểm chứng vận hành](docs/READINESS.md)
- [Hội thoại và model Zoho](docs/CHAT.md)
- [Kết nối ChatGPT web qua MCP local](docs/CHATGPT_MCP.md)

## Các dịch vụ

| Thành phần | Vai trò |
| --- | --- |
| monitor-api | Portal và API, cổng 8010 trên host |
| agent | Điều phối AI, yêu cầu token nội bộ |
| llm | Zoho/Gemini, OAuth và thống kê token |
| tools | MCP công cụ mạng chỉ đọc |
| monitor-mcp | MCP đọc bằng chứng đo từ database |
| monitor-worker | Giám sát định kỳ |
| monitor-notify | Xử lý hàng đợi thông báo |
| monitor-db | PostgreSQL, dữ liệu bền vững |
| chatgpt-mcp | MCP quản trị và lập đề xuất cho ChatGPT, chỉ trên mạng Docker |
| chatgpt-tunnel | Kết nối riêng tới ChatGPT, giao diện trạng thái tại localhost:8012 |

Tám dịch vụ Python dùng chung **một image `netops-product:latest`**;
PostgreSQL dùng `postgres:17-alpine`, tunnel dùng image chính thức OpenAI.
Mười container là các tiến trình riêng của cùng sản phẩm. Database không mở cổng ra ngoài.

## Dữ liệu và kiểm thử

Database đang dùng: volume `netops-product_monitor_pgdata`. Không chạy `docker compose down -v`
hoặc xóa volume này nếu muốn giữ dữ liệu. Bản sao trước khi dọn ở `backups/` và bị Git bỏ qua.
`data/device-logs/` chỉ chứa log vận hành được bạn cho phép đọc; không kèm dữ liệu demo.

Các bộ test Python và JavaScript dùng database hoặc fixture tạm.

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/*.cjs
```

Để cập nhật ứng dụng, commit và push lên nhánh `feature/*`, `fix/*` hoặc
`security/*`. Khi luồng tự động đã được cấu hình, workflow mở PR, đợi CI
và SonarCloud rồi gộp vào `main`. Bản phát hành đã kiểm thử được đưa lên GHCR
để VPS lấy theo digest. [Hướng dẫn CI/CD](docs/CI_CD.md)

Tài liệu demo và báo cáo kiểm thử cũ đã được lưu riêng trong `backups/`.
Các lần kiểm thử mới dùng thư mục tạm của hệ điều hành; không tạo dữ liệu trong sản phẩm.

Biểu mẫu **Công cụ chẩn đoán** giữ bản nháp riêng cho từng thiết bị và công cụ.
Đổi tab, đổi thiết bị, đồng bộ định kỳ hoặc chạy chẩn đoán báo lỗi không xóa cổng và
đường dẫn đang nhập. Bản nháp chỉ nằm trong bộ nhớ của tab trình duyệt, được xóa khi
tải lại trang hoặc đăng xuất; kết quả chẩn đoán đã lưu vẫn nằm trong database.
