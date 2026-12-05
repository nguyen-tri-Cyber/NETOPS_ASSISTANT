# Giám sát phòng máy — MVP

## Phạm vi và bản đồ chức năng

| Module | Trách nhiệm | Phụ thuộc |
|---|---|---|
| identity-guard | Khóa quy kết phép đo khi đổi IP/xung đột; duyệt lại; loại kết quả cũ | Inventory, Monitoring |
| lab-rooms | Phòng, số máy dự kiến, vị trí, switch/cổng uplink; gán thủ công/hàng loạt | Inventory, SNMP |
| lab-suggestions | Đề xuất từ MAC–Switch–Port; chỉ lưu khi admin xác nhận | lab-rooms |
| lab-dashboard | Tổng quan, lưới máy, trạng thái và thời điểm bằng chứng | Các module trên |

Thứ tự: identity-guard → lab-rooms → lab-suggestions → lab-dashboard → regression/build/browser.
Yêu cầu người dùng đã cho phép trực tiếp triển khai schema, API, giao diện và kiểm thử.

## Quyết định và tiêu chí chấp nhận

- Tái sử dụng FastAPI/SQLAlchemy/PostgreSQL, lịch worker, Discovery và SNMP hiện có. Không thêm dependency/container/agent hoặc lệnh cấu hình mạng.
- Phòng có tên tiếng Việt, vị trí, số máy dự kiến (0–1000), switch phụ trách tùy chọn, danh sách cổng phục vụ phòng và cổng uplink tùy chọn. Lưu trữ phòng thay cho xóa dữ liệu. Không suy diễn vị trí vật lý từ FDB.
- Mỗi asset thuộc tối đa một phòng; lệnh gán 1–100 asset là giao dịch nguyên tử, có xác nhận chuyển phòng và audit. Gán phòng không tự cấp phép giám sát. Mở đăng ký giám sát từ Inventory hiện có.
- Đề xuất chỉ dùng bằng chứng MAC–Switch–Port mới, duy nhất, không xung đột, không uplink/cổng chung. Khi nhiều phòng cùng phù hợp, chỉ hiển thị mơ hồ. Xác nhận phải kiểm tra lại bằng chứng hiện tại và digest để chống duyệt dữ liệu cũ.
- Viewer/operator đọc; admin quản lý phòng, gán, duyệt và xác nhận định danh. Dùng dependency phân quyền/CSRF/rate limit hiện có.
- Phân biệt có phản hồi, không phản hồi, chưa xác định, dữ liệu cũ, chưa giám sát và cần xác nhận định danh. ICMP thất bại không khẳng định máy tắt hoặc mất Internet.
- Thay đổi IP, xung đột hoặc tái sử dụng IP của asset đã đăng ký khiến target về unknown và khóa lưu phép đo. Khóa có tính bền vững; chỉ admin xác nhận với bằng chứng mới và revision đúng mới mở lại.
- Mỗi phép đo gắn host/revision. Khóa dòng target và so sánh revision/cấu hình/thời điểm trước khi ghi để kết quả đang chạy không vượt qua thay đổi định danh hoặc ghi đè kết quả mới. Lịch sử cũ được giữ, không dùng làm trạng thái hiện tại sau xác nhận lại.
- Migration chỉ bổ sung, không seed. Nâng cấp cả DB mới và DB tại 0009; downgrade giữ dữ liệu cho rollback mã nguồn.

## API

Tiền tố `/api/v2`: `GET/POST /lab/rooms`, `GET/PUT /lab/rooms/{id}`;
`POST /lab/rooms/{id}/assignments` (asset_ids, confirmed, replace_existing);
`POST /lab/rooms/{id}/unassignments` (asset_ids, confirmed);
`GET /lab/suggestions`, `POST /lab/rooms/{id}/suggestions/confirm` (items: asset_id, digest; confirmed);
`POST /inventory/{asset_id}/identity/confirm` (expected_revision, ip, confirmed).
GET danh sách phòng có phân trang; chi tiết phòng có phân trang máy; Inventory giữ pagination hiện có.
Lỗi theo quy ước hiện tại: 401/403/404/409/422, không trả bí mật SNMP.

## Mã nguồn và kiểm thử

Models/migration tại `services/monitoring`, API/service tách module; portal ES modules thuần.
Kiểm thử tại `tests/test_lab_*.py`, `tests/test_lab_view.cjs`; pytest và node:test.
Lệnh: `.venv/Scripts/python -m pytest -q`; `node --test tests/*.cjs`;
`docker build -f infra/Dockerfile -t netops-lab-mvp:local .`.
Kiểm tra migration SQLite và PostgreSQL nếu Docker sẵn; browser qua môi trường kiểm thử cách ly,
không tạo phòng/thiết bị mẫu trong production. Ghi riêng phép đo thật, giả lập và giới hạn chưa kiểm chứng.

## Ngoài phạm vi

DHCP Connector, topology vật lý, tự động phân phòng không duyệt, RCA, kết luận nguồn điện/Internet.

## Bàn giao

- [Hướng dẫn sử dụng và nghiệm thu tại trường](LAB_MONITORING_OPERATIONS.md).
- [Kết quả kiểm thử và giới hạn đã xác minh](LAB_MONITORING_VALIDATION.md).
