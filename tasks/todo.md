# Công việc quản lý mục tiêu

- [x] Kiểm thử và triển khai phân loại/migration, giữ dữ liệu và client cũ.
- [x] Hai workspace, form, dashboard, bộ lọc và trạng thái nhất quán.
- [x] Sự cố, thông báo, MCP và ngữ cảnh AI nhận phân loại.
- [x] Toàn bộ regression và kiểm chứng browser/runtime thật, không seed dữ liệu.
- [x] Đối chiếu phần A của docs/CHUONG_7_LAP_TRINH_MANG.md; ghi kết quả và giới hạn.

## AI quản trị có phê duyệt

- [x] Hợp đồng/model/migration: schema additive, proposal có TTL/digest/snapshot.
- [x] Controller: người thật đăng nhập admin + CSRF + mật khẩu; chống stale/replay.
- [x] MCP: catalog/propose/status, không có quyền approve.
- [x] Portal: review, duyệt/từ chối, mật khẩu ẩn, lịch sử và lỗi; render/API tests đạt.
- [x] Regression, backup/migration/build/deploy và kiểm chứng runtime.
- [ ] Kiểm tra trực quan desktop/mobile và bấm phê duyệt bằng trình duyệt thật:
  browser access host unavailable; native app approval timed out. Chưa tự duyệt đề xuất production.
## Thiết kế lại giao diện phê duyệt AI

- [x] Thẻ đề xuất với tên mục tiêu, trạng thái, lý do và hạn duyệt; ưu tiên mục đang chờ.
- [x] Bảng so sánh trước/sau bằng tiếng Việt; giữ dữ liệu gốc trong phần mở rộng.
- [x] Hộp xác thực thống nhất; cảnh báo riêng khi xóa và trạng thái đang xử lý.
- [x] 32 kiểm thử Node; Chrome 320–1440px sáng/tối không tràn ngang; thao tác hộp thoại với API giả lập.
- [x] Triển khai monitor-api, xác nhận các tài nguyên đang phục vụ trùng mã nguồn.

## Thống nhất Compose

- [x] Gộp MCP quản trị, tunnel và secret mounts vào compose.yaml; bỏ overlay riêng.
- [x] Setup lưu ID không bí mật trong .env; giữ nguyên key và dữ liệu, không tự bật lại stack.
- [x] Kiểm tra config, dry-run khởi động đủ 10 dịch vụ và xác nhận toàn bộ vẫn tắt.

## Giám sát phòng máy MVP

- [x] Identity guard: IP đổi/xung đột khóa quy kết; duyệt lại; chống kết quả cũ. Verify: tests/test_lab_identity.py.
- [x] Phòng/model/migration/API: tạo/sửa/lưu trữ, gán/bỏ gán nguyên tử, RBAC/audit. Verify: tests/test_lab_rooms.py và migration.
- [x] Đề xuất từ MAC–Switch–Port có digest và admin duyệt lại. Verify: mới/cũ/mơ hồ/uplink/chuyển phòng.
- [x] Portal Giám sát phòng máy: tổng quan/lưới/chi tiết/switch/uplink/trạng thái và form quản trị. Verify: Node tests + browser.
- [x] Regression: 415 Python, 52 Node; Docker build; PostgreSQL cách ly; Edge 320/390/768/1440px sáng/tối. Báo cáo: docs/LAB_MONITORING_VALIDATION.md. Chưa nâng production hoặc nghiệm thu LAN trường.
