# Độ trễ ICMP

Từ bản sửa ngày 04/12/2026, `check_results.latency_ms` và metric `latency`
của ICMP lấy RTT từ phản hồi lệnh ping, thay vì tổng thời gian thực thi.
Với nhiều phản hồi, công cụ MCP trả RTT trung bình trong `rtt_ms`.
Worker gửi một gói cho mỗi lần kiểm tra.

Windows trả `<1ms` được lưu bằng cận trên 1 ms, không suy đoán phần thập phân.
Hỗ trợ phản hồi Windows/Linux, IPv4/IPv6 và dấu thập phân chấm hoặc phẩy.
Không phản hồi, timeout hoặc không đọc được RTT thì độ trễ là null;
không thay thế bằng thời gian chạy tiến trình. Trạng thái khả dụng vẫn dựa
trên phản hồi ping, độc lập với việc đọc được RTT.

Metric `check_duration` (ms) lưu riêng tổng thời gian phép kiểm tra ICMP
hoàn tất, gồm phân giải DNS và chạy ping. Tra cứu qua endpoint metrics
hiện có, ghép theo `device_id` và `measured_at`. Không cần migration database.
Đích IP đã xác thực được truyền vào công cụ ping để tránh phân giải lại hostname.

Dữ liệu lịch sử trước bản sửa vẫn mang ý nghĩa cũ và không được tính lại.
Biểu đồ hoặc trung bình bao gồm cả dữ liệu trước và sau cập nhật có thể
hiển thị bước giảm; dùng khoảng thời gian sau triển khai khi so sánh RTT.

Kiểm thử: `python -m pytest tests/test_icmp_latency.py -q`.
