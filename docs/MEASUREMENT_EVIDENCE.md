# Đo và diễn giải độ trễ

## Phạm vi và tiêu chí

- Giữ tương thích các trường `latency_ms`, `rtt_ms`, `count`; chỉ thêm dữ liệu.
- Ping trả số gói gửi thực tế và echo reply đã quan sát; không coi thông báo
  unreachable của Windows là echo reply. Thiếu thống kê hoặc tiến trình bị dừng
  thì để số gói/tỷ lệ là null, không suy ra từ số gói yêu cầu.
- Gọi chỉ số mới là `icmp_no_reply_percent`, không gọi là tỷ lệ mất gói TCP/HTTPS.
  RTT chỉ mô tả những gói có phản hồi. Mỗi mẫu chỉ áp dụng cho nguồn và thời điểm đo.
- Cung cấp định nghĩa theo giao thức trong bằng chứng và công cụ đọc MCP.
  Không gộp RTT ping với độ trễ HTTPS thành một trung bình.
- Thống kê thành công kèm số mẫu, phạm vi thời gian và tổng lượt/timeout trong
  cùng phạm vi mục tiêu/thời gian trước bộ lọc kết quả. Không gán timeout bằng 0 ms.
- Giao diện và phản hồi AI nêu rõ ý nghĩa phép đo và giới hạn ICMP.
- Trung vị với số mẫu chẵn dùng trung bình hai giá trị giữa; không lấy riêng giá trị nhỏ hơn.
- Không sửa cấu hình mạng/CDN hoặc dữ liệu lịch sử; không thay đổi cấp phép mục tiêu.

## Kiểm chứng

`python -m pytest tests/test_measurement_interpretation.py -q`
và `node --test tests/*.cjs`, sau đó toàn bộ pytest và kiểm tra portal trên browser.

## Dữ liệu và giới hạn

Ping bổ sung `packets_sent`, `echo_replies`, `icmp_no_reply_percent`,
`sample_complete`. Trường `count` vẫn là số gói yêu cầu. Timeout của tiến trình
không cung cấp đủ mẫu hoàn chỉnh: không tự gán số gói đã gửi hoặc 100% không phản hồi.
Các trường mới đi qua bộ lọc dữ liệu an toàn của agent, phản hồi có kiểm chứng,
JSON chẩn đoán và metrics của ICMP. Không thêm cột database hoặc sửa mẫu cũ.

`measurement_context` của truy vấn checks chứa định nghĩa, thời điểm đầu/cuối,
tổng lượt, thành công, không đạt và timeout trong cùng bộ lọc mục tiêu/thời gian
trước `ok`/`error_code`. `stats.samples` vẫn chỉ đếm giá trị không null trong bộ
lọc thống kê đã chọn. Ngữ cảnh này không làm thay đổi tập records hoặc phân trang.
Thống kê latency với nhiều giao thức hiện hành bị từ chối bằng HTTP 422.

Phân loại giao thức của checks lấy từ cấu hình inventory hiện tại. Database cũ
không lưu snapshot giao thức cho mỗi lượt; không suy diễn lại lịch sử đã đổi
giao thức. `protocol_scope` nêu rõ giới hạn này. Các mẫu ICMP cũ không có thống kê
gói được hiển thị là chưa có dữ liệu, không được tính lại từ số gói yêu cầu.

MCP cung cấp định nghĩa và hướng dẫn diễn giải; ChatGPT bên ngoài cần đọc lại
dữ liệu mới. NetOps không thể sửa biểu đồ hoặc câu trả lời đã tạo trong một chat khác.
