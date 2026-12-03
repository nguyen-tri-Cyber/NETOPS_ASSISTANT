# AI đọc dữ liệu vận hành

AI được tra cứu dữ liệu toàn hệ thống qua backend đang xác thực người dùng,
không giới hạn ở 50 thiết bị mẫu hoặc thiết bị trên màn hình. Quyền đọc không
cấp quyền sửa dữ liệu hoặc dò mạng. Thiết bị tạm dừng/chưa cấp phép vẫn có thể
được tra cứu; các phép dò giữ nguyên kiểm soát cấp phép hiện có.

Hợp đồng: truy vấn có kiểu, tối đa 3 truy vấn/lượt, 50 bản ghi/trang, lọc theo
thiết bị (ID/tên/địa chỉ), dịch vụ, trạng thái và khoảng thời gian UTC có offset.
Có thể lọc thêm `target_category` (infrastructure/services) và `target_kind`
(router, switch, firewall, server, vm, website, api, database, dns, ssh, tls…).
Phân loại nghiệp vụ độc lập với `service_type` là phép đo và `target_scope` là
phạm vi kết nối. Có thể nhóm inventory theo category/kind. Chat mang phạm vi phân
hệ đang chọn; câu hỏi có phân hệ tường minh được thể hiện trong bằng chứng truy vấn.
Mỗi kết quả có tổng số khớp, con trỏ trang sau, nguồn và thời điểm đọc. Thống kê
chạy trên toàn bộ tập khớp, không tính từ trang mẫu. Model đề xuất truy vấn;
backend kiểm tra schema, quyền và dựng câu trả lời từ kết quả thật.

API: `POST /api/v2/ai/data/query` dùng cùng xác thực và CSRF của portal.
Ví dụ: `{"resource":"checks","device_id":1,"limit":10,"ok":false}`.
`fields` chọn các cột công khai; `aggregate=count` đếm toàn bộ tập khớp,
`group_by` thống kê theo nhóm. `aggregate=stats` tính min/max/trung bình trên
latency của checks hoặc giá trị của một metric xác định (`metric_name` bắt
buộc, không trộn đơn vị). Truy vấn sai bộ lọc/cột bị từ chối rõ ràng.
Trang bản ghi được xếp theo ID giảm dần; `before_id` là con trỏ trang tiếp.
Lịch sử chat giữ bộ lọc và con trỏ ngay cả khi phần trả lời bị rút gọn.

Phạm vi: thiết bị, phép kiểm tra, metrics, sự cố, chẩn đoán, thông báo và danh
mục chức năng. Chỉ admin được đọc metadata tài khoản, audit và cấu hình thông
báo đã lọc. Không đọc mật khẩu/hash, token, phiên đăng nhập, biến môi trường,
khóa bí mật, nội dung log thô hoặc cấu hình tùy ý. Không nhận SQL từ model.

Câu hỏi và lịch sử liên quan có thể được gửi tới provider AI đang cấu hình
(Zoho/Gemini) để chọn truy vấn. Kết quả tra cứu được backend trả trực tiếp,
không cần gửi toàn bộ database tới provider. Đường chẩn đoán hiện tại giữ
chính sách bằng chứng đã lọc. Dữ liệu lưu không được coi là chỉ dẫn thực thi.

Kiểm chứng: tra cứu thiết bị ngoài trang mẫu và thiết bị tạm dừng; phân trang,
thống kê toàn tập; từ chối truy vấn sai, vượt quyền và trường bí mật; kết quả
không sửa DB; kiểm tra đường chat và provider bằng dữ liệu giả lập. Khi không
có dữ liệu, báo rỗng; khi không lập được truy vấn, báo giới hạn rõ ràng.

Câu hỏi đọc dữ liệu lưu nếu lập truy vấn thất bại không được tự chuyển thành
chạy chẩn đoán mạng. Danh mục chức năng là dữ liệu ứng dụng quản lý, không
phải quyền tự đọc mã nguồn, filesystem hay tài liệu ngoài hệ thống. Không
đảm bảo trả lời được câu hỏi về dữ liệu chưa thu thập hoặc đã hết hạn lưu trữ.

Câu hỏi liệt kê thiết bị theo một dịch vụ (ví dụ “thiết bị nào đang dùng dịch
vụ HTTPS”) được giải thành bộ lọc inventory tại backend, không phụ thuộc model
lập truy vấn. Câu nối tiếp “còn TCP” kế thừa truy vấn thiết bị gần nhất trong
hội thoại, đổi loại dịch vụ và bỏ con trỏ trang cũ. Sau khi đổi chủ đề không
được lấy lại bộ lọc từ chủ đề cũ. Không có ngữ cảnh thì hỏi rõ phạm vi; không
tự suy ra danh sách rỗng. Câu hỏi có điều kiện ngoài mẫu vẫn cần planner và
phải báo lỗi truy vấn thay vì trả kết luận sự cố không liên quan.
