# Triển khai sản phẩm

## Cấu hình và khởi động

Một file `.env` và một file `compose.yaml` ở gốc. Compose tự chọn project `netops-product`,
đảm bảo lần chạy sau dùng lại đúng container/network/volume. Cổng HTTP mặc định 8010,
chỉ bind 127.0.0.1; một image Python dùng chung cho tất cả dịch vụ.

```powershell
docker compose up -d --build --wait
```

Khi dùng image đã publish: đặt `NETOPS_IMAGE=registry/owner/netops:<release>` trong `.env`,
đăng nhập registry và `docker pull` image, sau đó `docker compose up -d --no-build --wait`.
Không đổi tên volume khi cập nhật. Build chỉ được định nghĩa ở monitor-api để tránh build
cùng image nhiều lần; các dịch vụ còn lại dùng image đã build đó.

Gateway mặc định yêu cầu provider thật Zoho hoặc Gemini. Chế độ mock/connected không còn.
`MONITOR_ALLOWED_NETWORKS` chỉ là quyền probe; host/container vẫn cần route tới thiết bị.
Ứng dụng hiện được đóng gói cho máy chủ chạy Docker Compose; không thể tải nguyên Compose
vào Zoho AppSail để thay thế PostgreSQL và worker chạy thường trực.

## HTTPS khi đưa ra Internet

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

Đã có cấu hình đích dịch vụ thật trong `deploy/monitoring-targets.json`; máy hiện tại đã được
bổ sung các mục này qua API có xác thực. Không tự nạp chúng vào database khác hoặc giả lập trạng thái.
Máy VMware demo và thời gian cảnh báo được mô tả trong [hướng dẫn VM](VM_DEMO.md).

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
- Chỉ cung cấp log vận hành được phép trong `data/device-logs/`, map ID qua `NETOPS_DEVICE_LOG_SOURCES`.
- Telegram chưa cấu hình thì không gửi. Không dùng thông báo thử để kiểm tra triển khai.
- VM nằm trên laptop chỉ được cloud probe khi có VPN/route phù hợp.
- Khi đổi secrets/database/AI provider, chạy `docker compose up -d --wait` để cập nhật environment.
