# Giới hạn V2 tại thời điểm bàn giao nhánh

> **Cập nhật 02/12/2026:** Nội dung bên dưới là lịch sử bàn giao. Các giới hạn rate limit từng
> process, retry 3 lần, thiếu HTTPS/backup restore/multiworker test đã được xử lý và kiểm chứng
> theo [báo cáo vận hành hiện tại](28_OPERATIONS_REMEDIATION.md). SNMP/LLDP, tài nguyên hệ thống,
> VPN/Internet, token Telegram mới và các giới hạn production còn lại được ghi rõ ở báo cáo đó.

> **Cập nhật sau Docker lab Phase 5 (01/12/2026):** Các dòng cũ nói lab web/DNS/database/test-host, TLS expired, packet loss hoặc Gemini V2 *chưa kiểm chứng* đã được thay thế bởi [báo cáo mới](21_TEST_REPORT_V2.md). Docker lab đã chạy end-to-end trên máy local; đây vẫn chưa phải kiểm chứng production.

Giới hạn còn tồn tại: Telegram thật chưa thử vì không có bot token/chat ID; chưa có kiểm thử Case Study 12 ca live trong lượt Phase 5 này; rate limit trong bộ nhớ từng process và chỉ tính request đã xác thực, chưa chống brute-force trên request 401; role token dùng chung theo vai trò nên audit không phân biệt người; MCP nội bộ chưa có rate limit riêng. Netem chỉ được thử trên Docker Desktop với 20 mẫu TCP, chưa đo loss rate dài hạn. Việc cần root để đổi qdisc được giới hạn ở `lab-host` cô lập có `NET_ADMIN`; AI Agent không có Docker socket hay quyền fault injection. Chưa có kiểm thử nhiều worker PostgreSQL, tải dài hạn, backup/restore và VPS/VPN. Không công bố là production-ready.

- Chưa dùng credential Gemini/Telegram thật cho luồng V2, nên chưa xác nhận phân tích AI live và gửi cảnh báo đến người nhận thực. Test Telegram dùng HTTP mock transport và kiểm tra trạng thái thành công/lỗi; kiểm thử AI xác nhận fail-closed khi Gateway không có.
- Đường AI V2 đọc evidence từ DB và gọi Gemini Gateway cũ; 5 MCP tools V2 đã thử bằng SDK nhưng chưa được nối vào bộ lập kế hoạch của AI Agent Chương 7. Vì vậy chưa chứng minh AI tự chọn/truy vấn MCP tool V2.
- Lab Docker overlay mới kiểm tra cú pháp Compose và unit test fault DNS UDP. Build image lab từ Docker Hub bị TLS timeout; build offline tiếp theo bị hệ thống duyệt tự động từ chối vì hạn mức, nên chưa xác nhận web/DNS/database/test-host cùng chạy trong mạng lab.
- Chưa có kịch bản chứng chỉ hết hạn trong Docker lab hoặc packet loss tầng mạng. `drop` hiện mô phỏng ngắt kết nối ứng dụng; latency/503/DNS NXDOMAIN có code lab nhưng chưa xác nhận E2E Docker.
- Role-token là credential chia sẻ theo vai trò, chưa phải tài khoản cá nhân; bảng `api_users` chưa dùng. Rate limit tính trong từng process, không chia sẻ giữa nhiều replica. Audit ghi CRUD/incident, chưa ghi mọi lần đọc hoặc thất bại xác thực.
- Notification giao ít nhất một lần, có thể trùng sau crash đúng lúc gửi; retry tối đa 3 lần, chưa có backoff dài hoặc thao tác gửi lại thủ công.
- Lịch sử chưa có retention/partition; metrics mới lưu latency, chưa có packet loss %, CPU/RAM/interface metrics hoặc biểu đồ thống kê dài hạn.
- Migration đầu tạo schema từ metadata hiện hành; cần migration bất biến và kiểm thử nâng cấp từ nhiều phiên bản trước khi dùng dữ liệu vận hành lâu dài.
- Chưa triển khai và kiểm chứng VPN/VPS, firewall, HTTPS reverse proxy cho V2 hoặc backup/restore. API chỉ bind loopback mặc định; không công khai Internet.
- Chưa có test nhiều worker PostgreSQL chạy đồng thời, load test, chaos test hoặc security review độc lập. Demo Chương 7 vẫn có chế độ mock riêng; V2 không đọc dữ liệu mock.
