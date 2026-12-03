# Quản trị website qua giao diện

Website hiện nằm ở **Dịch vụ & Website**. Chọn loại **Website** hoặc **API**, sau đó
cấu hình phép đo và phạm vi kết nối. `target_category`/`target_kind` phân loại
nghiệp vụ; `target_scope` chỉ cấp phạm vi kết nối. Biểu mẫu mở từ **Hạ tầng mạng**
mặc định Router/ICMP thay cho Website/HTTPS. Xem [phân hệ mục tiêu](TARGET_MANAGEMENT.md).

## Yêu cầu

Admin thêm, sửa, bật/tắt và xóa website ngay trên portal. Không sửa `.env` hoặc
khởi động lại dịch vụ khi thay đổi danh sách website. Quyền và lịch sử lưu trong PostgreSQL.

## Hợp đồng và phạm vi

- `DeviceInput.target_scope`: `network` (mặc định tương thích API cũ) hoặc `public_web`.
- `public_web` hỗ trợ HTTP, HTTPS và TLS. Mỗi phép đo xác thực tất cả địa chỉ DNS là
  public unicast, ghim IP kết nối, giữ kiểm tra chứng chỉ và không theo redirect.
- `network` giữ quyền CIDR hiện có cho hạ tầng nội bộ. MCP mạng giữ phạm vi riêng.
- Chỉ Admin được thay đổi cấu hình, phạm vi và xác nhận quyền giám sát. Operator chỉ chạy
  phép kiểm tra trên thiết bị đã được cấp phép; Viewer chỉ đọc.
- Lỗi phạm vi phải có bản ghi đo/mã lỗi và lời giải thích. Worker không tự tắt thiết bị.
- Thiết bị chưa được cấp phép hoặc tạm dừng không phát sinh kết nối.

## Thực hiện

1. Migration bổ sung phạm vi cho thiết bị, giữ nguyên tài khoản và lịch sử đo.
2. Dùng phạm vi đã lưu cho worker, kiểm tra thủ công và chẩn đoán.
3. Form thêm/sửa mặc định website HTTPS công khai, giải thích phạm vi và lỗi rõ ràng.
4. Chuyển ba website hiện có và PortalUTH sang phạm vi công khai qua API Admin.

## Kiểm chứng

- Pytest: thêm/sửa/xóa, RBAC/CSRF, worker không cần biến môi trường domain, thu hồi quyền,
  DNS public đổi IP, DNS hỗn hợp/private/metadata bị chặn, lỗi được lưu, migration giữ lịch sử.
- Node: form gửi đúng phạm vi, lỗi đo hiển thị dưới dạng văn bản đã escape.
- Lệnh: `.venv/Scripts/python.exe -m pytest -q` và `node --test tests/*.cjs`.
- Runtime: build bằng `docker compose up -d --build --wait`, cập nhật PortalUTH qua API,
  kiểm chứng HTTP 200 và lượt đo tự động sau đó.

Không thêm thư viện mới; không gửi thử Telegram hoặc thay đổi nội dung website đích.
