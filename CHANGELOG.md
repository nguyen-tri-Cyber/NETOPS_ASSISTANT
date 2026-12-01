# Thay đổi bộ khung

## Cổng quản trị V2 · 01/12/2026

- Hợp nhất frontend V1 và monitoring V2 thành cổng tiếng Việt với tám trang quản trị; Chương 7 tại `/lab/chapter7`.
- Thêm theme sáng/tối, sidebar responsive, onboarding, form/dialog, trạng thái loading/trống/lỗi/backend gián đoạn.
- Dùng API/DB hiện tại cho thiết bị, polling, lịch sử, sự cố, thông báo, báo cáo CSV và bằng chứng/AI streaming.
- Vai trò được xác thực qua `/api/v2/session`; UI tuân thủ Admin/Operator/Viewer. Token chỉ trong bộ nhớ.
- Kiểm chứng bằng API tests, JS tests và trình duyệt với PostgreSQL riêng; xem `docs/24_PORTAL_VERIFICATION.md`.

## Bản bàn giao 30/11/2026

- Phạm vi demo 5 ngày, deadline 04/12/2026; thêm checklist và bảng giao leader.
- Đồng bộ tài liệu, phân biệt bắt buộc/mở rộng; giữ API fixture v0.1 tương thích.
- Sửa parser SSE của UI để nhận LF/CRLF/CR và dữ liệu UTF-8 chia chunk.
- Từ chối mode chưa hỗ trợ, không âm thầm chuyển sang mock.
- Thêm kiểm thử hồi quy cho hai lỗi; kết quả và giới hạn tại docs/08_VERIFICATION_REPORT.md.
