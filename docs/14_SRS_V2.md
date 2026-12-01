# SRS V2 — Real Network Operations (phạm vi đã triển khai)

## Mục tiêu

V2 là service giám sát độc lập, dùng dữ liệu đo từ thiết bị được chủ sở hữu cho phép. V1 Chương 7, Lab 7.1–7.3, Gemini Gateway, AI Agent và MCP cũ giữ nguyên. V2 không được tự sửa cấu hình mạng hay thực thi shell từ AI.

## Yêu cầu chức năng và tiêu chí

| ID | Yêu cầu | Nghiệm thu tối thiểu |
|---|---|---|
| V2-01 | CRUD device | Lưu PostgreSQL; host, loại dịch vụ, chu kỳ, timeout, enabled/authorized; từ chối input sai |
| V2-02 | Kiểm tra thật | ICMP, DNS, TCP, HTTP(S), TLS; chỉ thiết bị được cấp phép và IP trong CIDR allowlist; kết quả có timestamp/error code |
| V2-03 | Scheduler | Chạy container riêng, không phụ thuộc Gemini; lease/row lock tránh claim trùng, timeout và concurrency hữu hạn |
| V2-04 | Lịch sử | Check results và latency metrics tồn tại sau restart; dashboard đọc từ DB |
| V2-05 | Incident | Mở sau 3 check lỗi liên tiếp; phục hồi sau 2 check thành công liên tiếp; một incident mở/device; acknowledge |
| V2-06 | Alert | Telegram khi cấu hình; lưu trạng thái gửi/lỗi và không tạo nhiều notification cho một event |
| V2-07 | AI | Chỉ gửi bằng chứng đã lọc tới Gemini Gateway; trả lỗi rõ nếu Gateway mock/offline; không kết luận root cause khi chưa đo đủ |
| V2-08 | MCP | Streamable HTTP SDK với 5 tool chỉ đọc về device, metrics, incidents, HTTP, TLS; yêu cầu token; không mở port ra host |
| V2-09 | Auth | Bearer token theo vai trò Admin/Operator/Viewer; backend kiểm tra quyền; rate limit; audit CRUD/incident |
| V2-10 | Lab | Mạng Docker internal, dịch vụ web/DNS/database/test host; chỉ trong Lab Mode mới đổi fault state |

## Quy tắc an toàn

`authorized=true` là xác nhận kỹ thuật do Admin nhập sau khi có phép của chủ sở hữu, không thay thế quy trình cấp phép ngoài hệ thống. Không giám sát đích chưa được duyệt. DNS resolution được kiểm tra toàn bộ IP trả về trước khi kết nối; TCP/HTTP/TLS kết nối tới IP đã pin. Không có Docker socket, shell tool hoặc quyền ghi cấu hình cho AI. Không có mock fallback trong V2.

`MONITOR_MODE=production` là mặc định; overlay `compose.lab.yaml` đặt `MONITOR_MODE=lab` và chỉ image lab có thể chạy fault controller. Giá trị `mock` bị từ chối khi khởi tạo V2.

## Phạm vi chưa hoàn tất

Xem [giới hạn](20_V2_LIMITATIONS.md). Đặc biệt: chưa chứng minh gửi Telegram/Gemini bằng credential thật, chưa chứng minh triển khai VPS/VPN, chưa có phép đo packet loss định lượng và kịch bản TLS hết hạn trong Docker lab.
