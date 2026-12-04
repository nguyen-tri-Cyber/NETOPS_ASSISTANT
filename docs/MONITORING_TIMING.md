# Timeout và lịch giám sát

Bản sửa ngày 04/12/2026 áp dụng cho API kiểm tra thủ công và worker.

## HTTP, HTTPS và TLS

`timeout_seconds` là ngân sách chung từ lúc bắt đầu phân giải DNS đến khi nhận
dòng trạng thái HTTP, hoặc hoàn thành bắt tay TLS với phép đo TLS. Giới hạn DNS
riêng vẫn được áp dụng nếu nhỏ hơn ngân sách còn lại. Mỗi thao tác socket dùng
thời gian còn lại theo đồng hồ đơn điệu; không được cấp lại toàn bộ timeout.
HEAD trả 405/501 sẽ thử GET trong cùng hạn chót, không mở một ngân sách mới.
Socket được đóng cả khi TLS lỗi hoặc hết hạn. Lớp async không cộng thêm 1 giây.

Hết hạn trả `ok=false`, `error_code=TIMEOUT`, `latency_ms=null`. Không báo thành
công cho phản hồi đến sau hạn chót. Thời gian trả kết quả có thể lệch nhỏ do OS
và lịch chạy của Python; không phải cam kết thời gian thực cứng. Resolver hệ
điều hành hoặc khởi tạo SSL context trong thread có thể kết thúc sau khi lớp
async đã trả timeout; chúng không được phép tiếp tục sang bước kết nối tiếp theo.

`latency_ms` của HTTP(S) vẫn đo từ lúc bắt đầu kết nối TCP đến dòng trạng thái,
bao gồm cả HEAD và GET nếu cần. Metric `check_duration` (ms) lưu riêng tổng thời
gian lượt đo HTTP(S)/TLS thành công, lỗi HTTP, hoặc timeout, kể cả DNS. ICMP
tiếp tục dùng RTT như mô tả trong [ICMP_LATENCY.md](ICMP_LATENCY.md).

## Chu kỳ cố định

Worker giữ mốc đến hạn trước khi nhận lượt kiểm tra. Lịch tiếp theo là mốc đó
cộng một hoặc nhiều chu kỳ, chọn mốc đầu tiên nằm sau lúc hoàn tất. Ví dụ mốc
12:00:00, chu kỳ 60 giây, phép đo xong 12:00:07 thì lịch tiếp theo là 12:01:00.
Nếu xong 12:02:15 thì chuyển đến 12:03:00; không chạy bù các lượt đã lỡ.

Các vị trí đồng thời được bổ sung khi phép đo hoàn tất; mục tiêu nhanh không
phải chờ mục tiêu chậm nhất trong một batch. Worker kiểm tra mục tiêu đến hạn
mỗi giây khi có vị trí trống, nên thời điểm thực tế có thể lệch nhỏ so với mốc
lịch. Khi tất cả vị trí đều bận, ưu tiên mục tiêu đến hạn sớm hơn.

PostgreSQL tiếp tục dùng row lock và lease có thời hạn để ngăn các worker cùng
nhận một lượt. Chỉ lease hiện hành được cập nhật lịch khi lưu kết quả. Sau crash,
lease hết hạn cho phép nhận lại; lần phục hồi có thể lấy hạn lease làm mốc mới.
Chạy kiểm tra thủ công không thay đổi lịch định kỳ.

`check_results.checked_at` và `metrics.measured_at` của lượt mới ghi thời điểm
bắt đầu phép đo, thay vì thời điểm hoàn thành. Do đó khoảng cách giữa hai kết
quả mới phản ánh chu kỳ bắt đầu. Không sửa dữ liệu lịch sử; cặp kết quả nằm hai
bên thời điểm triển khai có thể có khoảng cách khác thường. Không cần migration.

## Kiểm chứng

`python -m pytest tests/test_probe_deadline.py tests/test_monitoring_schedule.py -q`
kiểm tra phản hồi nhỏ giọt, ngân sách DNS chung, HEAD/GET chung hạn chót, dừng
trước TLS khi hết hạn, lịch cố định, bỏ lượt lỡ, chạy thủ công, lease cũ và mục
tiêu nhanh tiếp tục chạy trong khi một mục tiêu khác còn chờ.
