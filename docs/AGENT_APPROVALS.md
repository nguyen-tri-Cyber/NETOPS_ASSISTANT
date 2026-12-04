# AI quản trị NETOPS_ASSISTANT có phê duyệt

Phạm vi người dùng đã chọn: trước mắt chỉ quản trị NETOPS_ASSISTANT, không SSH,
shell, thay đổi cấu hình router/switch/VM hay triển khai hạ tầng bên ngoài.

## Hợp đồng

AI tiếp tục có quyền đọc quản trị. AI có thể lập đề xuất cho 9 thao tác sẵn có:
device.create/update/delete/check/diagnostic, incident.acknowledge,
notification.retry, telegram.update, user.create. Chưa có lệnh tùy ý.
Đề xuất gồm UUID, tham số đã validate, ảnh chụp cấu hình trước thay đổi, lý do,
digest SHA256 và hạn 10 phút. Không lưu password vào đề xuất.

Chỉ người dùng đăng nhập cookie với role admin, CSRF hợp lệ và nhập lại đúng
mật khẩu hiện tại mới được duyệt hoặc từ chối trên portal. Token nội bộ/AI hoặc
Bearer admin không được phê duyệt. Mật khẩu tài khoản mới chỉ được nhập bởi người
duyệt khi thực hiện user.create, không đi qua MCP.

Luồng: pending → executing → succeeded/failed; hoặc rejected/expired/stale.
Duyệt gắn với đúng digest, khóa đề xuất và mục tiêu, claim trạng thái bằng compare
and swap để ngăn replay/concurrent approval. Tái sử dụng endpoint nghiệp vụ đã
validate với cùng Session; không mở quyền admin trực tiếp qua MCP. Sau commit
nghiệp vụ, executing không được tự chạy lại nếu kết quả chưa xác định.
Claim executing được commit bền vững trước thao tác; sau đó khóa và kiểm tra lại
snapshot trong transaction nghiệp vụ để tránh khoảng trống giữa claim và thực hiện.

Snapshot chỉ gồm cấu hình cần duyệt, không dùng latency/last_check/status biến
động định kỳ. Nếu cấu hình mục tiêu đã đổi, từ chối duyệt và yêu cầu lập đề xuất mới.
Audit ghi người đề xuất, người duyệt/từ chối và kết quả. Approval routes không ghi
mật khẩu hoặc token vào audit/result. Câu nói “đồng ý” trong chat không là quyền duyệt.

## Thứ tự triển khai và nghiệm thu

1. Model/migration và hợp đồng; backup PostgreSQL trước migration.
2. Controller đề xuất/phê duyệt và kiểm thử auth, CSRF, password, digest, TTL,
   stale, replay và các thao tác thực tế trên DB tạm.
3. MCP proposal tools chỉ gọi controller qua capability riêng; read-only DB giữ nguyên.
4. Panel phê duyệt trong Cài đặt của portal; review JSON trước/sau, password ẩn,
   trạng thái lỗi, lịch sử và nút tải lại. HTML được escape và kiểm tra desktop/mobile.
5. Full tests, build/migration/deploy, kiểm tra runtime không duyệt đề xuất thật
   hoặc thực hiện thay đổi production thay người dùng. Người dùng thử bằng đề xuất
   có chủ đích và tự duyệt trên portal.

## Kết quả kiểm chứng

- Bộ Python đầy đủ 333 kiểm thử đạt trước khi thêm 2 ca bảo mật/dispatch cuối;
  chạy lại riêng toàn bộ 8 ca approval đạt. Tổng 335 ca đã được kiểm chứng;
  30 kiểm thử JavaScript đạt. Một cảnh báo deprecation Starlette/AnyIO sẵn có.
- Đủ 9 thao tác được kiểm thử trên DB tạm, gồm kiểm tra/chẩn đoán với probe giả lập,
  acknowledge/retry/settings và tạo tài khoản có mật khẩu chỉ do người duyệt cung cấp.
- Backup PostgreSQL: `backups/agent-approvals-20261204/postgresql.dump`, có SHA256.
- Docker build/deploy thành công, migration `0007_agent_proposals` đã chạy.
- Runtime: đủ 14 công cụ; catalog 9 hành động trả 200; token MCP gọi approve bị
  401; các assets JS/MJS trả 200 đúng MIME; database MCP vẫn read-only.
- Không tạo hay duyệt đề xuất production để thử; hàng đợi vẫn trống lúc kiểm tra.
- Chưa kiểm tra trực quan desktop/mobile hoặc bấm duyệt trên trình duyệt thật:
  browser access host unavailable, native app approval timed out. Render/XSS được
  kiểm chứng bằng test; luồng API được kiểm chứng bằng cookie/CSRF/password trên DB tạm.
## Giao diện xem xét đề xuất

Phần **Cài đặt → Phê duyệt AI** ưu tiên đề xuất đang chờ, hiển thị tên mục tiêu,
lý do, trạng thái và hạn duyệt ngay trên từng thẻ. Khi sửa cấu hình, bảng so sánh
chỉ hiển thị các trường thay đổi, với nhãn tiếng Việt và đơn vị đo. Toàn bộ dữ liệu
gốc vẫn có thể mở trong **Dữ liệu kỹ thuật**. Thống kê chỉ tính các đề xuất đã tải.

Hộp xác nhận dùng cùng nội dung xem xét, yêu cầu mật khẩu quản trị viên và có cảnh
báo riêng cho xóa vĩnh viễn. Kiểm tra giao diện gồm 32 bài kiểm thử Node, ảnh ở
320–1440px với nền sáng/tối, và thao tác hộp thoại trên Chrome với API giả lập
(mật khẩu bắt buộc, CSRF/digest, duyệt/từ chối, lỗi và xóa mật khẩu sau xử lý).
Không thực hiện phê duyệt dữ liệu thật trong bước kiểm tra giao diện.
