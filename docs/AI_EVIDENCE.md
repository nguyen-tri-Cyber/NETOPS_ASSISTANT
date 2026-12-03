# Kết luận AI có bằng chứng

Phạm vi: đường chat/phân tích thiết bị, kết quả công cụ MCP và thời gian trên portal.
Không thêm phép dò mạng hoặc tự thay đổi cấu hình.

- Công cụ trả mã lỗi, loại lỗi, nguồn và thời điểm UTC. Phân biệt kết quả đo
  không đạt với công cụ không thực thi được, bị chặn phạm vi hoặc sai tham số.
  Chỉ mã lỗi/thông báo trong danh mục kiểm soát được gửi cho model; không gửi
  host, IP, exception gốc hoặc nhật ký thô.
- Thời gian trong API/bằng chứng luôn có offset UTC; portal và bản kết luận
  dùng giờ Việt Nam (UTC+7). Thời gian không rõ không được tự đoán.
- Backend tạo danh sách nhận xét từ số liệu và mã tham chiếu (check, incident,
  inventory, live tool). Model chọn mã nhận xét và bước kiểm chứng từ danh sách.
  Backend kiểm tra mã và tự dựng câu đã xác nhận; không hiển thị văn bản tự do
  của model như một kết luận. Dữ kiện mới nhất và sự cố đang chọn luôn được giữ.
- Phản hồi sai cấu trúc/tham chiếu: thông báo rõ và hiển thị bản tóm tắt dữ liệu
  thật. Không giả là kết quả do model đã xác nhận. Lỗi provider vẫn là lỗi provider.
- DNS thất bại chỉ xác nhận bước DNS thất bại tại nguồn/thời điểm đo; không
  khẳng định server chết, firewall hỏng hay mất kết nối hoàn toàn. Các kết quả
  từ worker và MCP có thể ở môi trường/thời điểm khác nhau và được ghi riêng.

Thứ tự: chuẩn hóa thời gian/lỗi → danh sách bằng chứng → kiểm tra phản hồi →
kiểm thử toàn bộ. Tiêu chí: không lọt host/IP/bí mật, không lọt kết luận không
có tham chiếu, không lệch 7 giờ, vẫn đọc được bằng chứng khi công cụ lỗi.

Giới hạn: cơ chế này đảm bảo câu xác nhận khớp dữ liệu đầu vào, không đảm bảo
phép đo phản ánh toàn bộ mạng hoặc tự tìm được nguyên nhân gốc. Đổi lại, câu
trả lời chẩn đoán dùng mẫu có kiểm chứng thay cho văn bản tự do. Lời chào vẫn
được trả lời hội thoại bình thường; lịch sử hội thoại không được dùng làm bằng
chứng mới.

Luồng tra cứu dữ liệu toàn hệ thống được bổ sung riêng, xem
[AI_DATA_ACCESS.md](AI_DATA_ACCESS.md). Luồng này có thể trả tên, địa chỉ và
cấu hình thiết bị thực cho người có quyền; không dùng quy tắc alias của luồng
chẩn đoán để che tên trong câu hỏi liệt kê thiết bị. Model chọn truy vấn có
kiểu; backend đọc DB và trả kết quả trực tiếp, giữ nguồn, bộ lọc và phân trang.

Giới hạn chẩn đoán trực tiếp là 2 phép mỗi lượt và được gửi rõ qua `max_calls`
cho Gateway. Agent vẫn kiểm tra giới hạn tại chỗ, bỏ qua đề xuất trùng/không
được cấp phép; kế hoạch lỗi không được làm mất phần phân tích bằng chứng đã
lưu. Thông báo phải phân biệt chưa có phép đo mới với kết quả đo thất bại.

Phần trả lời chính dùng 2–3 đoạn ngắn: kết quả quan trọng, điều chưa kết luận
được và một bước kiểm chứng phù hợp. Các công cụ có cùng kết quả được gộp;
kết quả trái nhau vẫn được nêu riêng. Mã check/tool, nguồn, thời gian và lỗi
kỹ thuật được giữ trong mục mở rộng **Bằng chứng và công cụ**, không lặp lại
trong lời giải thích chính. Việc rút gọn vẫn dùng câu do backend dựng từ bằng
chứng đã kiểm tra, không nhận thêm kết luận tự do từ model.

Khi đồng bộ inventory, portal đối chiếu thiết bị đang chọn; thiết bị bị xóa,
tạm dừng hoặc thu hồi cấp phép làm kết thúc yêu cầu phân tích đang chạy và
chuyển về tổng quan. Bản nháp và lịch sử hiển thị được giữ; lịch sử gửi tiếp
cho model chỉ thuộc cùng thiết bị/sự cố. Không suy ra sự cố đã bị xóa chỉ vì
không nằm trong trang 500 sự cố gần nhất. API chat trả mã ngữ cảnh cụ thể khi
sự cố/thiết bị mất giữa lúc đồng bộ và gửi; portal bỏ ngữ cảnh đó để lần gửi
tiếp theo không lặp lại lỗi. Làm mới bằng chứng không xóa hội thoại/bản nháp.
