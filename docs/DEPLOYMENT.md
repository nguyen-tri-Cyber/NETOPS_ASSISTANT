# Triển khai sản phẩm

## Cấu hình và khởi động

Một file `.env` và một file `compose.yaml` ở gốc. Compose tự chọn project `netops-product`,
đảm bảo lần chạy sau dùng lại đúng container/network/volume. Cổng HTTP mặc định 8010,
chỉ bind 127.0.0.1; một image Python dùng chung cho tất cả dịch vụ.

Cấu hình chính bao gồm cả `chatgpt-mcp` và `chatgpt-tunnel`. Trước lần chạy đầu trên
máy mới, thiết lập `NETOPS_TUNNEL_ID` và các file secret theo
[hướng dẫn ChatGPT MCP](CHATGPT_MCP.md#chạy-trên-windows). Không đưa key vào Compose
hay Docker image. Sau đó dùng `docker compose up` / `docker compose down` cho cả 10 dịch vụ.

```powershell
docker compose up -d --build --wait
```

Đặt `NETOPS_TOOLS_TOKEN` trong `.env` trước khi nâng cấp. Chạy
`python scripts/product_ops.py provision-tools-token --env-file .env` để tạo token 32 byte
ngẫu nhiên trực tiếp trong file. `agent` dùng token này khi gọi MCP của `tools`.
`NETOPS_INTERNAL_TOKEN` tiếp tục dùng cho liên lạc nội bộ giữa `monitor-api`, `agent` và `llm`.
Khởi chạy các dịch vụ từ cùng một phiên bản để client và server dùng cùng cơ chế xác thực.

Khi dùng image đã publish: đặt `NETOPS_IMAGE=registry/owner/netops:<release>` trong `.env`,
đăng nhập registry và `docker pull` image, sau đó `docker compose up -d --no-build --wait`.
Không đổi tên volume khi cập nhật. Build chỉ được định nghĩa ở monitor-api để tránh build
cùng image nhiều lần; các dịch vụ còn lại dùng image đã build đó.

Gateway mặc định yêu cầu provider thật Zoho hoặc Gemini. Chế độ mock/connected không còn.
`MONITOR_ALLOWED_NETWORKS` chỉ là quyền probe; host/container vẫn cần route tới thiết bị.
Ứng dụng hiện được đóng gói cho máy chủ chạy Docker Compose; không thể tải nguyên Compose
vào Zoho AppSail để thay thế PostgreSQL và worker chạy thường trực.

## HTTPS khi đưa ra Internet

### Giám sát website công khai

Đăng nhập Admin → Thiết bị → Thêm thiết bị. Chọn **Website công khai trên Internet**,
nhập hostname (không thêm `https://` hoặc đường dẫn), chọn HTTPS, cổng 443, đường dẫn `/`,
chu kỳ 60 giây và timeout 10 giây. Xác nhận được phép giám sát rồi lưu.
Thêm, sửa, bật/tắt và xóa website có hiệu lực ngay qua database; không sửa `.env`,
không khởi động lại container. Xem [quản trị website](WEBSITE_MANAGEMENT.md).
API và worker phân giải DNS mỗi lần kiểm tra, giữ xác thực chứng chỉ/SNI và chỉ kết nối
tới IP đã kiểm tra. Domain được phép phải chỉ trả địa chỉ IP public; DNS trả cả địa chỉ
nội bộ bị từ chối. Không cần cấp toàn bộ dải IP Cloudflare/Vercel khi CDN đổi IP.
Phạm vi `public_web` áp dụng cho probe HTTP/HTTPS/TLS trong monitoring; công cụ MCP mạng vẫn
tuân theo `MONITOR_ALLOWED_NETWORKS`. Kiểm tra trang chủ không thay thế kiểm tra API,
database hay luồng đăng nhập của ứng dụng. HTTP 3xx hiện được ghi nhận là khả dụng;
probe không theo redirect để tránh kết nối sang đích ngoài phạm vi.

### Cung cấp HTTPS cho portal NetOps

Cần tên miền, chứng chỉ được tin cậy và reverse proxy. Không công khai PostgreSQL, Agent hay MCP.
Có thể dùng reverse proxy trên host tới `127.0.0.1:8010`, hoặc overlay cùng sản phẩm:

```powershell
# .env: NETOPS_TLS_CERT_DIR=<thư mục chứa server.crt và server.key>
docker compose -f compose.yaml -f deploy/compose.https.yaml up -d --build --wait
```

Overlay mở HTTPS mặc định 3443 trên loopback, đặt cookie Secure và tin đúng IP proxy nội bộ.
Cổng HTTPS này là tùy chọn có chủ đích cho TLS, không phải một bản demo khác.
Nếu cần bind công khai, chỉnh bind cho TLS theo firewall và hạ tầng của bạn; không dùng
cookie không Secure trên giao diện Internet. Giữ HTTP 8010 ở loopback.

## Backup và restore

```powershell
python scripts/product_ops.py backup --container netops-product-monitor-db-1 --output backups/release-backup.dump
```

Công cụ tạo checksum JSON bên cạnh file dump. Sao chép backup ra nơi lưu trữ riêng;
backup trên cùng đĩa không bảo vệ được lỗi ổ cứng. Không commit `.env`, log, certificate hoặc backup.

Restore chỉ vào database PostgreSQL mới, rỗng, có container tên riêng:

```powershell
python scripts/product_ops.py restore-empty --container <container-db-rong> --input backups/release-backup.dump
```

Không xóa database hiện hành để thử restore. Công cụ từ chối đích có bảng sẵn.

## Đặc điểm vận hành

`deploy/monitoring-targets.json` chứa ba website Internet thật đã được thêm qua API có xác thực.
Danh sách giám sát hiện chỉ giữ ba website này; các mục nội bộ và VMware không còn được giám sát.
Mỗi mục website cần `target_scope=public_web` trong cấu hình API khi dùng trên máy mới.
Không tự nạp chúng vào database khác hoặc giả lập trạng thái.

Để cập nhật các file nhật ký bằng chứng đo thực tế đã cấp quyền cho AI:

```powershell
python scripts/product_ops.py export-check-logs --container netops-product-monitor-db-1
```

Các file `data/device-logs/measurement-<id>.log` là snapshot 10 phép đo gần nhất từ PostgreSQL,
có nguồn và thời gian xuất. Chúng không phải log hệ điều hành guest và không tự cập nhật;
chạy lại lệnh để làm mới. Khi thêm thiết bị mới, thêm mapping ID tương ứng vào
`NETOPS_DEVICE_LOG_SOURCES` trong `.env` và chạy lại Compose. Không đưa các file này vào image hoặc Git.

- `monitor-api` chạy Alembic upgrade trước khi phục vụ HTTP. Rollout mặc định một API instance.
- Session, rate limit, lịch sử đo và hàng đợi thông báo lưu trong PostgreSQL.
- `monitor-worker` và `monitor-notify` phải chạy liên tục; restart policy `unless-stopped`.
- **Tổng quan** báo mục tiêu quá hạn khi phép đo của phiên định danh hiện hành cũ hơn
  `max(180 giây, 3 × chu kỳ)`. Mục tiêu mới chờ phép đo đầu tiên trong cùng khoảng thời gian.
  Viewer có thể đọc số liệu tại `GET /api/v2/operations/freshness`. Phép đo thất bại mới vẫn
  được tính là dữ liệu mới. Chỉ số này cho biết dữ liệu có đến đúng hạn hay không.
- Compose giới hạn nhật ký stdout/stderr của mỗi container ở 3 tệp, mỗi tệp tối đa khoảng
  10 MB. Cấu hình có hiệu lực khi container được tạo lại. Dung lượng PostgreSQL theo chính
  sách lưu dữ liệu riêng.
- Chỉ cung cấp log vận hành được phép trong `data/device-logs/`, map ID qua `NETOPS_DEVICE_LOG_SOURCES`.
- Telegram chưa cấu hình thì không gửi. Không dùng thông báo thử để kiểm tra triển khai.
- Máy chạy NetOps cần luôn bật và có Internet để worker đo các website đúng chu kỳ.
- Khi đổi secrets/database/AI provider, chạy `docker compose up -d --wait` để cập nhật environment.
