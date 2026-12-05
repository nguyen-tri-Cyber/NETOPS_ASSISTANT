# Kết quả kiểm chứng Giám sát phòng máy MVP

Ngày: **05/12/2026 (UTC+7)**. Nền mã nguồn: `2c6568d`.

## Kết quả trên mã nguồn cuối

| Kiểm tra | Kết quả quan sát |
|---|---|
| `.venv/Scripts/python -m pytest -q` | **415 passed**, 109 cảnh báo deprecation từ các thư viện; 116,66 giây |
| `node --test tests/*.cjs` | **52 passed**, 0 failed/skip |
| `git diff --check` | Đạt, không lỗi khoảng trắng; Git thông báo quy tắc chuyển LF/CRLF trên Windows |
| Docker build | Đạt; tag riêng `netops-lab-mvp:local`, không thay tag của stack production |
| SQLite migration | Nâng schema thực tế trước `0010`, giữ thiết bị/kết quả cũ; downgrade/re-upgrade giữ phòng |
| PostgreSQL thật | Đạt trên DB UUID cách ly trong container DB hiện có; không tạo container mới |
| Edge headless + API thật | Đạt các luồng quản trị/viewer với đăng nhập cookie và CSRF, SQLite tạm, bằng chứng fixture tổng hợp |
| Trạng thái production sau kiểm thử | Vẫn `0009_discovery`, chưa có bảng `lab_rooms`; 10 container hiện có vẫn chạy, các DB `netops_lab_verify_*` đã được dọn |

## Nội dung đã kiểm tra

- Quản lý phòng, tên trùng, dữ liệu sai, lưu trữ và đọc lại; gán nguyên tử, gán lặp không nhân đôi,
  chuyển phòng cần xác nhận, bỏ gán không xóa Inventory hoặc target.
- Đề xuất không tự gán; từ chối bằng chứng đổi/cũ, cổng chung, uplink và nhiều phòng phù hợp.
  Digest gắn bằng chứng, phiên bản phòng và gán hiện tại để chặn duyệt dữ liệu cũ.
- Đổi IP, tái sử dụng IP và xung đột khóa định danh. Phép đo đang chạy bị loại khi cấu hình/
  phiên bản đổi; kết quả có thời điểm cũ không ghi đè phép đo mới. Xác nhận lại ở cùng IP cũng
  vô hiệu hóa kết quả trước đó. Chẩn đoán và SNMP có kiểm tra định danh tương ứng.
- Xác nhận định danh cần đúng revision và bằng chứng mới; từ chối binding chỉ được cập nhật
  bằng echo, dữ liệu cũ hoặc xung đột. Sau xác nhận là chưa xác định, không lấy lịch sử cũ làm
  trạng thái hiện tại. Snapshot SNMP trước thời điểm xác nhận không coi là hiện hành.
- PostgreSQL: nâng từ schema `0009` đã loại các cột/bảng mới để tái hiện DB cũ, giữ nguyên bản ghi
  thiết bị/check; đổi IP trong khi worker đang chờ phép đo; xác nhận lại; hai lệnh gán đồng thời
  cho một asset chỉ tạo một membership; rollback/re-upgrade giữ membership và lịch sử.
- Browser: tạo/sửa phòng, xem sáu trạng thái, mở chi tiết máy, duyệt đề xuất, xác nhận định danh,
  bỏ gán/gán hàng loạt qua bộ chọn kiểm kê, gán/chuyển hàng loạt trực tiếp từ Inventory;
  viewer chỉ đọc. Không ghi nhận JavaScript exception. Không tràn trang tại **320/390/768/1440px**,
  cả sáng và tối.

Kiểm thử đã phát hiện lỗi tràn thanh thao tác trên 320px và trường hợp snapshot SNMP ở cùng IP
vẫn bị coi là hiện hành sau xác nhận định danh. Cả hai đã được sửa và kiểm tra lại. Các lỗi của
script kiểm thử ban đầu (chờ module đăng nhập và biến headers) đã được sửa; bảng trên chỉ ghi
kết quả của lần chạy cuối thành công.

## Bằng chứng có thể mở tại máy này

- `backups/lab-browser/report.json`: tóm tắt luồng browser cuối.
- `backups/lab-browser/overview-desktop.png`: tổng quan phòng.
- `backups/lab-browser/grid-{320,390,768,1440}-{light,dark}.png`: ảnh lưới ở từng kích thước.
- `backups/lab-postgres-verification.json`: kết quả PostgreSQL cách ly.
- Chạy lại bằng `scripts/verify-lab-browser.cjs` và `scripts/verify-lab-postgres.py`.

Ảnh và báo cáo trong `backups/` bị Git bỏ qua. Fixture chỉ nằm trong `tests/`, không được
đóng gói vào image production. Build Docker không có nghĩa là các dịch vụ đang chạy đã được cập nhật.

## Giới hạn chưa kiểm chứng

- Chưa triển khai migration/image mới vào production hoặc đóng gói lại ZIP `dist/`.
- Chưa có truy cập LAN/switch/máy tính của trường để đối chiếu MAC, ifIndex, ACL, ICMP và uplink thật.
  Browser dùng bằng chứng tổng hợp; PostgreSQL dùng bản ghi kiểm thử, không phải bản sao dữ liệu trường.
- Regression có các bài SNMP/Discovery chạy simulator và giao thức mạng thật trong môi trường kiểm thử;
  kết quả đó không thay cho nghiệm thu phần cứng tại trường.
- Chưa đo tải lớn, chạy dài hạn hoặc xác minh hiệu năng ở giới hạn 1000 máy/phòng.
- ICMP không xác thực phần cứng; khóa chỉ phản ứng khi có bằng chứng mới về thay đổi/xung đột.
  Không kết luận máy tắt hoặc mất Internet từ ICMP không phản hồi.

Hướng dẫn triển khai và nghiệm thu: [LAB_MONITORING_OPERATIONS.md](LAB_MONITORING_OPERATIONS.md).
