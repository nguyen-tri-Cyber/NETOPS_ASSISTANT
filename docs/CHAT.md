# Hội thoại với trợ lý

Vào **Trợ lý AI** tại http://localhost:8010. Tin nhắn của bạn và câu trả lời được hiển thị
theo thứ tự trong cùng một hội thoại. Gửi xong ô nhập trống ngay; có thể soạn câu tiếp theo
khi trợ lý đang trả lời. Nhấn Enter để gửi, Shift + Enter để xuống dòng.

Trên máy tính, khung chat nằm bên trái và bảng bằng chứng luôn hiển thị bên phải.
Trên màn hình nhỏ, hai khung xếp dọc để dễ đọc.
Khi chọn tổng quan, khung bằng chứng hiển thị số lượng theo từng trạng thái,
danh sách toàn bộ thiết bị và thời điểm đồng bộ. Chọn tên thiết bị để xem các phép đo chi tiết.

**Dừng** ngắt câu trả lời đang chạy. **Cuộc trò chuyện mới** bắt đầu lại. Đổi thiết bị hoặc
ngữ cảnh sự cố cũng bắt đầu hội thoại mới để tránh trộn bằng chứng của các mục tiêu.
Đăng xuất hoặc tải lại trang sẽ xóa lịch sử trong bộ nhớ trình duyệt.

Giao diện giữ tối đa 20 lượt hỏi/đáp trong phiên. Mỗi câu hỏi chuyển tối đa 4 lượt hoàn tất
gần nhất cho mô hình; phản hồi lỗi/dừng không được dùng làm ngữ cảnh. Backend giới hạn
kích thước và vai trò lịch sử, đồng thời thay tên/IP của mục tiêu hiện tại bằng bí danh.
Lịch sử không cấp thêm quyền chạy công cụ hoặc truy cập mục tiêu ngoài phạm vi.

## Zoho đang dùng

Cấu hình trên máy này: `LLM_MODE=zoho`, deployment `glm-flash-47`.
Phản hồi thật đã kiểm chứng trả model **`crm-di-glm47b_30b_it`**.
Tên model được lấy từ phản hồi nhà cung cấp, hiển thị ở đầu chat và dưới từng câu trả lời,
không lấy tên Gemini để gắn nhãn cho Zoho. Các secret vẫn chỉ nằm trong `.env`.
`/api/v2/services` có metadata model/deployment từ gateway; model trống sau khi gateway
khởi động sẽ được cập nhật khi nhận câu trả lời đầu tiên.

Các câu hỏi đếm thiết bị đọc trực tiếp PostgreSQL, được ghi nhãn nguồn dữ liệu tương ứng;
không ghi nhận chúng như lời gọi model. QuickML trả câu trả lời hoàn chỉnh; ứng dụng hiển thị
phản hồi thật khi nhận được, không tạo hiệu ứng token giả.

Đã kiểm chứng: hai tin nhắn liên tiếp qua Zoho thật, ô nhập tự xóa, giữ bản nháp,
ngữ cảnh lượt trước, model thực tế, Enter/Shift + Enter, hội thoại mới,
theme sáng/tối và màn hình 1440/768/320 px. Không có lỗi JavaScript trong lượt kiểm tra trình duyệt.
