# Demo bằng VMware/VirtualBox

Các máy VMware/VirtualBox bên ngoài thư mục dự án được giữ nguyên.
Dùng đúng sản phẩm đang chạy ở **http://localhost:8010**, không dựng bộ lab Docker.

## Máy demo đã cấu hình trên máy này

- VMware: `D:\Nam4\mayao\Ubuntu 64-bit.vmx`.
- Thiết bị trong portal: **VMware Ubuntu Demo**, phép đo ICMP tới `192.168.246.136`.
- IP đã được VMware Tools cung cấp và đối chiếu với MAC `00:0c:29:09:e2:61`.
- Kiểm tra mỗi 10 giây, timeout 3 giây. Sau 3 lần lỗi liên tiếp sẽ mở sự cố;
  sau 2 lần thành công liên tiếp sẽ xác nhận phục hồi. Thời gian còn phụ thuộc timeout và lịch worker.
- Telegram đã bật với bot và người nhận cũ; token giữ riêng trong `.env`.
- Có thể tắt Ubuntu bằng **Shut Down** rồi bật lại trong VMware để demo. Giữ Docker Desktop
  và stack NetOps chạy trong suốt quá trình; tắt cả laptop thì worker không thể gửi cảnh báo.
- Nếu IP VM thay đổi, sửa IP thiết bị và CIDR `/32` trong `MONITOR_ALLOWED_NETWORKS`,
  rồi chạy `docker compose up -d --wait`. Không lấy địa chỉ DHCP cũ làm bằng chứng IP hiện tại.

Các mục NetOps Portal, Agent, Zoho Gateway, Network Tools, Monitoring MCP và PostgreSQL
giám sát dịch vụ thật của sản phẩm. Cấu hình mẫu nằm ở `deploy/monitoring-targets.json`.
Hai mục thử lỗi cũ đã ngừng đo; lịch sử và sự cố cũ vẫn được giữ để đối chiếu.

## Thêm máy hoặc dịch vụ khác

1. Khởi động máy ảo; chọn mạng host-only hoặc bridged để Windows host có đường tới IP VM.
2. Ghi lại IPv4 VM và cổng dịch vụ cần demo (HTTP/HTTPS/TCP/DNS).
3. Thêm CIDR VM vào `MONITOR_ALLOWED_NETWORKS` trong `.env`, ví dụ IP VM là
   `192.168.56.10` thì chỉ thêm `192.168.56.10/32`. Không dùng `0.0.0.0/0`.
4. Chạy `docker compose up -d --wait` để worker, API và MCP nhận allowlist mới.
5. Đăng nhập portal → Thiết bị → thêm IP VM, đúng giao thức/cổng và xác nhận được phép giám sát.
6. Bấm kiểm tra hoặc chờ worker; xem lịch sử, sự cố và hỏi AI về thiết bị đã chọn.
7. Để minh họa sự cố, dừng dịch vụ trên VM bạn quản lý rồi bật lại;
   hệ thống mở sự cố sau 3 lần lỗi liên tiếp và phục hồi sau 2 lần kiểm tra thành công.

Firewall VM phải cho phép đúng kết nối từ host/container. Allowlist không tạo route;
Docker Desktop phải thực sự kết nối được IP host-only/bridged đó. Nếu NAT không cho
kết nối trực tiếp, dùng bridged/host-only phù hợp hoặc port forwarding được quản trị cho phép.

Không xóa thiết bị thật để tạo dữ liệu demo. Không đổi quyền thiết bị không thuộc phạm vi được phép.
Máy chủ cloud muốn kiểm tra VM local cần VPN/đường mạng riêng, hoặc vận hành trên máy cá nhân.
