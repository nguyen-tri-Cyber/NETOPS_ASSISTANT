# Kiểm chứng vận hành — 03/12/2026

Sản phẩm đang chạy tại http://localhost:8010 bằng một Compose stack.

## Dữ liệu đã bổ sung

- 6 mục giám sát dịch vụ thật: Portal HTTP, Agent HTTP, Zoho Gateway HTTP,
  Network Tools HTTP, Monitoring MCP TCP và PostgreSQL TCP.
- VMware Ubuntu Demo: ICMP tới `192.168.246.136`, chu kỳ 10 giây, timeout 3 giây.
  IP được VMware Tools cung cấp và đối chiếu đúng MAC của VM.
- Giữ mục worker-to-api có sẵn. Tổng cộng 8 mục tiêu đang bật, đều online ở lần kiểm chứng cuối.
- Ngừng đo hai mục thử lỗi cũ; giữ nguyên cấu hình, lịch sử và sự cố để đối chiếu.
- Bật lại bot Telegram và người nhận cũ. Secrets chỉ trong `.env`, không đóng gói vào image.
- 8 snapshot nhật ký phép đo từ PostgreSQL, có timestamp và nguồn rõ ràng,
  được map theo ID thiết bị để công cụ chỉ đọc đúng file đã cấp phép.

## Kết quả kiểm chứng

- Tắt Ubuntu bằng VMware soft shutdown: worker ghi nhận lỗi ICMP thực tế,
  mở sự cố sau 3 lần lỗi và Telegram xác nhận đã gửi cảnh báo.
- Bật lại Ubuntu: worker ghi nhận 2 phép đo thành công liên tiếp, đóng sự cố
  và Telegram xác nhận đã gửi thông báo phục hồi. VM đang được giữ ở trạng thái bật.
- API thiết bị, trạng thái dịch vụ, inventory topology, telemetry, lịch sử,
  bằng chứng, chẩn đoán ICMP, sự cố, thông báo, tài khoản, audit và cấu hình Telegram trả thành công.
- Sau khi người dùng cho phép gửi bằng chứng đo tới Zoho, AI phân tích VM thành công,
  dùng cả PostgreSQL, monitoring MCP và ping qua MCP mạng thật.
- Công cụ đọc được snapshot nhật ký của VM. Snapshot không phải log hệ điều hành guest.
- 198 kiểm thử Python và 10 kiểm thử JavaScript đạt. Quét bí mật và kiểm tra whitespace đạt.
- [Giao diện hội thoại](CHAT.md) đã được kiểm chứng qua Zoho thật, có lịch sử trong phiên,
  ngữ cảnh gần nhất và metadata model lấy từ phản hồi nhà cung cấp.

## Sửa lỗi trong quá trình kiểm chứng

- Câu hỏi đếm thiết bị đọc số tổng hợp PostgreSQL của toàn hệ thống, kể cả khi dropdown
  đang chọn một thiết bị. Không yêu cầu AI lập kế hoạch ping cho câu hỏi thống kê.
  Phân biệt số đã khai báo, số đang giám sát, online/offline và các mục tạm dừng.
- Thẻ bằng chứng dùng số tổng hợp thay vì số phần tử trong mẫu chi tiết tối đa 50 thiết bị;
  dropdown có lựa chọn rõ ràng “Tổng quan tất cả thiết bị”. Nhãn gateway dùng chung cho Zoho/Gemini.
- HTTP thử GET khi dịch vụ từ chối HEAD bằng 405 hoặc 501, tránh báo offline sai.
- ICMP dùng timeout của thiết bị, có giới hạn bởi cấu hình toàn cục.
- Các dịch vụ dùng cùng mạng giám sát; tránh DNS trả thêm IP ngoài phạm vi cho phép.

## Giới hạn dữ liệu

Telemetry hiện chứa độ trễ đo thật; chưa có collector CPU/RAM/băng thông.
Topology hiện là inventory thiết bị, chưa có nguồn LLDP/CDP/SNMP để xác minh liên kết vật lý.
Không chèn các chỉ số hoặc liên kết giả để lấp chỗ trống.
Tham khảo [demo VMware](VM_DEMO.md) và [triển khai](DEPLOYMENT.md).
