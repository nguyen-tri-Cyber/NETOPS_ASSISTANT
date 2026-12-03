# Kiểm chứng vận hành — 03/12/2026

> Bản ghi lịch sử trước khi tách hai phân hệ. Số lượng mục tiêu và kiểm thử bên
> dưới là snapshot cũ. Kết quả cập nhật, migration giữ dữ liệu và đối chiếu Case
> Study Chương 7 nằm tại [TARGET_MANAGEMENT.md](TARGET_MANAGEMENT.md).

NetOps chạy tại http://localhost:8010 bằng một Docker Compose stack.

## Phạm vi đang giám sát

| Website | Phép đo | Chu kỳ | Timeout |
| --- | --- | --- | --- |
| sannha.site | HTTPS, cổng 443, đường dẫn / | 60 giây | 10 giây |
| uth.dashboardg4.click | HTTPS, cổng 443, đường dẫn / | 60 giây | 10 giây |
| 3-d-map-uth.vercel.app | HTTPS, cổng 443, đường dẫn / | 60 giây | 10 giây |

Cả ba đã trả HTTP 200 và có lượt đo định kỳ do worker lưu trong PostgreSQL.
Trạng thái tiếp tục cập nhật theo phép đo thật; xem portal để biết kết quả mới nhất.
Danh sách cấu hình nằm trong [monitoring-targets.json](../deploy/monitoring-targets.json).

## Cấu hình và dữ liệu

- Chỉ ba website trên có trong danh sách thiết bị. Các mục tự giám sát nội bộ đã được xóa.
- Quyền domain chính xác đặt trong `MONITOR_ALLOWED_HOSTS`; HTTPS xác thực chứng chỉ,
  kiểm tra mọi địa chỉ DNS và kết nối tới IP đã kiểm tra. DNS trỏ về mạng riêng bị từ chối.
- Volume `netops-product_monitor_pgdata` giữ tài khoản, lịch sử đo và sự cố của website.
- Snapshot `measurement-11.log`, `measurement-12.log`, `measurement-13.log` chứa phép đo
  thật đã xuất. Đây là snapshot, không phải log backend của các website và không tự cập nhật.
- Bí mật nằm trong `.env`, không có trong Git hoặc gói Docker.
- Database đã được sao lưu trước khi dọn mục tiêu. Tài liệu demo và báo cáo cũ đã chuyển
  vào ZIP lịch sử trong `backups/`; các bản backup không đưa vào gói phát hành.

## Kiểm chứng phần mềm

- 213 kiểm thử Python đạt sau thay đổi giám sát theo tên miền.
- 11 kiểm thử JavaScript đạt ở lần kiểm chứng giao diện gần nhất.
- Build Docker và khởi động stack thành công; portal và endpoint health trả HTTP 200.
- Test dùng dữ liệu tạm riêng, không ghi dữ liệu giả vào database đang vận hành.

## Giới hạn hiện tại

- Kiểm tra trang chủ HTTPS chưa chứng minh backend, database hay nghiệp vụ đăng nhập hoạt động.
- HTTP 3xx được xem là khả dụng; probe không đi theo redirect sang đích khác.
- Telemetry có độ trễ đo thật; chưa có collector CPU/RAM/băng thông.
- Topology thể hiện danh sách thiết bị, chưa xác minh liên kết vật lý.
- Zoho QuickML trả câu trả lời hoàn chỉnh rồi mới gửi SSE; chưa có token streaming thật từ Zoho.
- Portal mặc định dùng HTTP trên loopback. HTTPS cần bật overlay và cung cấp chứng chỉ hợp lệ.
- Chưa có minh chứng MCP Inspector hoặc bảng phân tích đủ OWASP Top 10 for LLM.

Xem [triển khai và backup](DEPLOYMENT.md), [hội thoại AI](CHAT.md) và [Zoho](ZOHO_QUICKML.md).
