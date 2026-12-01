# Sử dụng cổng quản trị mạng

> Luồng token bên dưới là phiên bản portal trước khi hợp nhất. Sản phẩm hiện tại dùng
> đăng nhập tài khoản/mật khẩu và tự khôi phục session, không có menu Lab.
> Xem [hướng dẫn thống nhất](26_UNIFIED_PRODUCT_GUIDE.md).

## Kết nối và thiết bị đầu tiên

1. Mở `/` trên frontend hoặc Monitoring API, chọn **Kết nối** và nhập API token được cấp.
2. Backend xác định Admin/Operator/Viewer. Token chỉ giữ trong bộ nhớ tab; tải lại trang cần kết nối lại.
3. Admin chọn **Thêm thiết bị**, nhập tên không dấu, IP/hostname, loại dịch vụ, cổng nếu cần,
   chu kỳ và thời gian chờ. Chỉ đánh dấu cấp phép khi chủ sở hữu đã cho phép.
4. Chờ worker hoặc chọn **Kiểm tra** để lưu một phép đo thực. Chưa có phép đo được hiển thị riêng,
   không coi là trực tuyến. Nếu bị từ chối, kiểm tra enabled/authorized và dải mạng backend.

## Tám trang quản trị

| Trang | Thao tác |
|---|---|
| Tổng quan | Trạng thái gần nhất, thiết bị mất kết nối, sự cố chưa xác nhận, phân bố thiết bị |
| Thiết bị | Tìm theo tên/địa chỉ/dịch vụ, lọc trạng thái; Admin thêm/sửa/xóa; Operator chạy kiểm tra |
| Giám sát mạng | Chọn thiết bị, khoảng 1 giờ/24 giờ/7 ngày/toàn bộ mẫu đã tải; biểu đồ và bảng phép đo |
| Sự cố | Lọc thiết bị, đang mở/chưa xác nhận/đã xác nhận/đã phục hồi; tiếp nhận và mở AI |
| Trợ lý AI | Đọc bằng chứng, các trường đã đo và dữ liệu thiếu; Operator/Admin gọi Gemini hoặc dừng |
| Thông báo | Đọc trạng thái giao nhận, số lần thử, thời gian tạo/gửi; không có thao tác gửi giả |
| Báo cáo | Tổng hợp ảnh chụp dữ liệu, xuất CSV UTF-8, không suy diễn SLA từ một tập mẫu |
| Cài đặt | Đổi/ngắt token, theme hệ thống/sáng/tối, chu kỳ cập nhật; Admin đọc audit log |

Mục **Lab · Chương 7** tách biệt, giữ luồng thực hành V1 và nhãn chế độ mô phỏng/thật.

## Đọc lịch sử và bằng chứng

Biểu đồ dùng thời điểm thực của phép đo; không chuyển dữ liệu thiếu thành độ trễ 0.
API trả tối đa 500 phép đo/chỉ số gần nhất mỗi thiết bị; bộ lọc thời gian áp dụng trong tập này.
Sự cố và thông báo cũng giới hạn 500 bản ghi gần nhất. Số sự cố trên dashboard và báo cáo
thuộc tập này, không phải tổng không giới hạn. Nhật ký Admin giới hạn 100 hoạt động.

Một sự cố mở sau ba phép đo thất bại liên tiếp và phục hồi sau hai phép đo thành công.
**Xác nhận** chỉ ghi nhận người tiếp nhận, không đóng hoặc sửa nguyên nhân sự cố.
Mở AI từ từng sự cố sẽ giữ ID, thiết bị, thời gian và ghi rõ bằng chứng là các phép đo gần nhất,
không phải bản snapshot tại thời điểm mở sự cố. JSON nằm trong phần mở rộng tùy chọn.

Gemini chỉ nhận bằng chứng đã rút gọn, không chứa host/IP, credential hoặc log thô.
Gợi ý AI cần được kiểm chứng; AI không đổi cấu hình. Khi Gateway vắng mặt hoặc chưa bật Gemini,
bằng chứng vẫn đọc được. Thành công, lỗi, gián đoạn và dừng stream đều có trạng thái riêng.

## Cập nhật, lỗi và quyền

Mặc định làm mới mỗi 30 giây; có thể chọn 1 phút, 2 phút hoặc thủ công. Tab ẩn, dialog đang mở
và AI đang chạy sẽ tạm hoãn polling. Không chồng chu kỳ đồng bộ. Dữ liệu đã tải có thời điểm đồng bộ;
khi backend mất kết nối có cảnh báo dữ liệu cũ và nút làm mới. Các kết quả thiết bị là phép đo gần nhất,
không phải bảo đảm rằng worker vẫn đang chạy: kiểm tra thời gian phép đo/lịch kiểm tra khi cần.

Viewer không thấy nút thay đổi thiết bị, kiểm tra, xác nhận hoặc gọi AI. Operator không thấy CRUD
hay audit log. Backend vẫn kiểm tra quyền cho mọi yêu cầu, kể cả gọi API trực tiếp.
Các lỗi xác thực, thiếu quyền, xung đột tên, validation, giới hạn tần suất và dịch vụ chưa sẵn sàng
được giải thích bằng tiếng Việt. Form thiết bị không nhận secret Telegram/Gemini/PostgreSQL.

Nếu bước kết nối báo không tìm thấy API xác thực phiên (HTTP 404), frontend và backend
đang lệch phiên bản hoặc proxy đang trỏ sai cổng. Kiểm tra `/api/v2/session` trên Monitoring API:
khi chưa nhập token, bản mới trả 401; bản cũ thiếu endpoint trả 404. Cập nhật đúng service
`monitor-api` trong Compose project đang sử dụng, giữ nguyên file môi trường và PostgreSQL volume.

## Truy cập và thiết bị di động

Theme theo hệ thống hoặc lưu tùy chọn sáng/tối trong localStorage (không lưu token).
Sidebar thu gọn ở mobile, menu đóng bằng Escape. Các bảng rộng cuộn ngang trong khung bảng.
Dialog giữ focus, hỗ trợ Tab/Shift+Tab và Escape khi không xử lý yêu cầu.
Tooltip dấu `?` giải thích thuật ngữ, hỗ trợ hover/focus. Có liên kết bỏ qua điều hướng.
