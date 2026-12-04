# MCP quản trị chỉ đọc

## Yêu cầu

ChatGPT được đọc toàn bộ dữ liệu vận hành của NETOPS_ASSISTANT, gồm tên/IP và
cấu hình mục tiêu (kể cả tạm dừng/chưa cấp phép), checks, metrics, incidents,
diagnostics, notifications/deliveries, audit đầy đủ, metadata tài khoản, cấu hình
runtime, thời hạn phiên, rate counters và các file log vận hành được mount.
Không cung cấp mật khẩu/hash, API key, token, cookie/CSRF, chuỗi kết nối có bí mật.
Không có SQL tùy ý, shell, phép đo mới, thao tác ghi hoặc đọc tùy ý filesystem host.

## Hợp đồng và triển khai

- Server quản trị riêng `chatgpt-mcp`; server `monitor-mcp` của agent giữ nguyên.
- Giữ tên 5 công cụ đã kết nối; trả tên thật và trạng thái/cấu hình đầy đủ.
- Bổ sung catalog, query_data có filter/time/count/group/stats và phân trang,
  metadata backend, tổng quan và đọc log theo nguồn được khai báo.
- Dùng readOnlyHint cho mọi công cụ. PostgreSQL của tiến trình quản trị mặc định
  read-only; token riêng qua Docker secret; chỉ tunnel-client được cấp token này.
- Mỗi trang tối đa 50 bản ghi truy vấn; đọc trang tiếp bằng next_before_id.
  Metadata dùng offset; log dùng offset byte. Tổng dữ liệu không bị giới hạn một trang.
- Kết quả có nguồn và thời điểm đọc. Online là kết quả đã lưu, không là đo trực tiếp.
- File log chỉ đọc từ các thư mục mount chuyên dụng. Usage LLM và stdout Docker
  chưa được lưu thành file thì báo thiếu nguồn, không giả định có dữ liệu.

## Nghiệm thu

Test trên SQLite tạm chứng minh đọc đủ dữ liệu ngoài UI, phân trang không bỏ sót,
lọc chính xác, bí mật bị loại cả trong JSON/text/log, chặn traversal và SQL/write,
không thay đổi bảng dữ liệu. Bộ test cũ của monitor-mcp vẫn đạt. Runtime đối chiếu
inventory thật, công cụ mới, phiên PostgreSQL read-only và polling tunnel.
Sau deploy, refresh NetOps trên ChatGPT để nhận schema/công cụ mới.

Sau nâng cấp [phê duyệt](AGENT_APPROVALS.md), server có thêm 3 công cụ catalog,
lập đề xuất và xem trạng thái. Database MCP vẫn chỉ đọc; riêng hàng đợi đề xuất
được tạo qua controller có capability riêng. Không có công cụ approve/execute.

## Kiểm chứng trên máy triển khai

- 326 kiểm thử Python đạt, gồm 7 kiểm thử MCP quản trị mới; một cảnh báo
  deprecation Starlette/AnyIO sẵn có.
- Docker build thành công; chatgpt-mcp healthy; tunnel ready và polling không lỗi.
- Runtime phát hiện đủ 11 công cụ, tất cả có readOnlyHint. Inventory trả đủ
  6 mục tiêu với tên/domain thật, kiểm tra audit và runtime settings thành công.
- PostgreSQL báo default_transaction_read_only=on; UPDATE không tác động dòng
  nào cũng bị chặn bởi ReadOnlySqlTransaction, transaction đã rollback.
- Kiểm thử MCP cũ giữ nguyên phạm vi và vẫn đạt. Chưa xác nhận ChatGPT đã refresh
  công cụ mới hoặc đã gọi công cụ sau đợt nâng cấp này.
