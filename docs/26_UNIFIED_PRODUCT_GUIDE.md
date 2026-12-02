# NetOps Assistant thống nhất

> Cập nhật 02/12/2026: sản phẩm chính đã chạy ở **8010**, test ở **18130**. Xem
> [báo cáo xử lý vận hành](28_OPERATIONS_REMEDIATION.md) cho lệnh chạy `.env.production.local`,
> build offline, backup/restore, HTTPS, retry nhiều người nhận và các giới hạn còn lại.

## Một điểm truy cập

`compose.product.yaml` là stack sản phẩm: chỉ `monitor-api` publish một cổng HTTP.
Agent, Gemini Gateway, MCP V1, Monitoring MCP, worker, notification worker và PostgreSQL
ở mạng private. Người dùng không cần mở frontend V1 hoặc kết nối Monitoring API thủ công.
Portal không còn menu Lab; đường `/lab/*` và proxy V1 trên application gateway mặc định tắt.

Mã V1, `labs/`, tài liệu Chương 7 và bài kiểm thử vẫn được giữ. Muốn học tập, dùng
`scripts/run_demo.py`/`compose.yaml` riêng; không đưa dữ liệu mô phỏng vào sản phẩm.

## Khởi tạo và đăng nhập

Backend cần các giá trị sau trong file môi trường riêng, không commit:

- `NETOPS_ADMIN_USERNAME`: tên Admin ban đầu.
- `NETOPS_ADMIN_PASSWORD`: mật khẩu riêng ít nhất 12 ký tự.
- `NETOPS_INTERNAL_TOKEN`: chuỗi ngẫu nhiên riêng cho gateway gọi Agent.
- `MONITOR_DB_PASSWORD`, `MONITOR_MCP_TOKEN`: credential dịch vụ nội bộ.
- `GEMINI_API_KEY`, `GEMINI_MODEL`: dùng Gateway hiện có ở chế độ Gemini thật.

Admin ban đầu được tạo trong bảng `api_users` khi chưa có Admin. Thay bootstrap password
ở môi trường không tự reset mật khẩu tài khoản đã có. Admin có thể cấp thêm tài khoản
từ **Cài đặt → Cấp tài khoản**, chọn Admin/Operator/Viewer.

Sau khi mở cổng sản phẩm, nhập **tên đăng nhập + mật khẩu**. Dashboard tự tải dữ liệu;
tải lại trang sẽ khôi phục phiên còn hiệu lực. Không có bước nhập API token.
Phiên có thời hạn 8 giờ, dùng cookie HttpOnly/SameSite=Lax; session ID được hash trong DB.
Mật khẩu được hash bằng scrypt và salt riêng. Mutation phải kèm CSRF token của phiên;
frontend xử lý tự động. Đăng xuất thu hồi session trong database.

Trên HTTPS đặt `NETOPS_COOKIE_SECURE=1` và cấu hình reverse proxy chuyển đúng Host/scheme.
Chỉ dùng `0` trên HTTP loopback khi phát triển. Các token Bearer cũ giữ cho automation,
không phải luồng đăng nhập của người dùng. Không chia sẻ credential giữa các môi trường.

## Chạy sản phẩm

Ví dụ dùng file `.env.product.local` riêng cho bootstrap và internal token:

```powershell
docker compose --env-file .env --env-file .env.v2.local --env-file .env.product.local -p netops-product -f compose.product.yaml up --build -d --wait
```

Cổng lấy từ `MONITOR_HOST_PORT` (mặc định 8010). Khi nâng cấp stack có dữ liệu, giữ đúng
Compose project và named volume `monitor_pgdata` đã dùng. Không tạo project mới nếu mục tiêu
là nâng cấp database hiện hữu; không chạy `down -v` trên dữ liệu cần giữ.
Migration `0003_unified_product` thêm `user_sessions` và `diagnostic_results`; không xóa
thiết bị, lịch sử, metrics, sự cố hay thông báo. Volume vẫn là nguồn dữ liệu duy nhất.

Để kiểm thử với các đích Lab thật, thêm `compose.lab.yaml` và `compose.product-lab.yaml`.
Overlay sau chỉ nối MCP Tools vào mạng đích kiểm thử, không thêm menu hoặc cổng sản phẩm.

## Các chức năng liên thông

| Khu vực | Dữ liệu và hành vi |
|---|---|
| Tổng quan / Thiết bị / Sự cố | Tiếp tục dùng repository, worker và cơ chế incident V2 đã kiểm chứng |
| Giám sát → Lịch sử | Checks và biểu đồ latency theo thời gian từ PostgreSQL |
| Giám sát → Công cụ | Ping, DNS, TCP, HTTP, HTTPS, TLS; đích lấy từ device đã cấp phép, không nhập IP tự do |
| Giám sát → Topology | Inventory thiết bị, địa chỉ cấu hình, trạng thái và thời điểm phép đo có nguồn DB |
| Giám sát → Telemetry | Metrics đã lưu, tên/đơn vị/thời gian/nguồn; không bổ sung CPU hoặc bandwidth giả |
| Trợ lý AI | Chat tự do trong phạm vi dữ liệu, chọn thiết bị hoặc mở từ từng sự cố |
| Cài đặt | Phiên, theme, polling, cấp tài khoản và audit theo người dùng |

Chẩn đoán thủ công được lưu riêng, có protocol/source/time/actor. Chúng không đổi cấu hình
device hoặc làm đóng/mở sự cố bằng một protocol khác với phép đo định kỳ đã cấu hình.
Tất cả đích vẫn qua kiểm tra CIDR/hostname/timeout hiện tại của probe và MCP V1.

Chat lấy lại context tại backend: inventory, trạng thái, sự cố và các phép đo của device.
Client không được tự gửi evidence/host. Agent gọi planner V1, bind alias `device-N` vào
device được cấp phép, đọc Monitoring MCP, chạy tối đa hai công cụ trực tiếp qua MCP V1,
rồi tổng hợp bằng Gemini Gateway. Cổng do model chọn phải khớp cấu hình device.
Gemini nhận context đã rút gọn, alias thay địa chỉ cấu hình; không nhận log thô.
UI phân biệt dữ kiện/giả thuyết/dữ liệu thiếu, hiển thị từng công cụ, nguồn và usage thật.
Nếu dịch vụ vắng mặt hoặc không bật Gemini, hiển thị lỗi rõ ràng và giữ bằng chứng;
không tự chuyển sang mock.

`read_log` V1 vẫn được giữ. Để dùng trong sản phẩm, Admin cấu hình
`NETOPS_DEVICE_LOG_SOURCES` dạng JSON `{device_id: log_id}` và mount thư mục log thật
read-only vào MCP Tools, đặt `MCP_LOG_DIR` tới thư mục đó. Không có mapping thì Agent
không được gọi `read_log`; log mẫu Chương 7 không được chọn tự động.
Stack sản phẩm mặc định dùng `/var/log/netops`, không trỏ về thư mục nhật ký mẫu V1.
MCP vẫn giới hạn ID, đường dẫn, số dòng, kích thước và redaction như trước.

## Ranh giới dữ liệu

Chưa có collector LLDP/CDP/SNMP để xác minh liên kết vật lý: Topology không vẽ đường nối
router/switch hoặc đường định tuyến giả. Chỉ hiển thị inventory có nguồn xác thực và ghi
rõ phần còn thiếu. Telemetry chỉ có chỉ số collector hiện tại đã đo, không suy diễn
packet loss định lượng hoặc tài nguyên hệ thống. Giới hạn dataset được ghi trên UI/API.

## API chính

| API | Quyền |
|---|---|
| `POST /api/v2/auth/login`, `POST /auth/logout` | Đăng nhập / phiên + CSRF |
| `GET /api/v2/session` | Phiên hoặc automation token |
| `GET, POST /api/v2/users` | Admin |
| `GET /api/v2/topology`, `/telemetry`, `/services` | Viewer |
| `GET /devices/{id}/diagnostics` | Viewer |
| `POST /devices/{id}/diagnostics` | Operator |
| `POST /api/v2/chat` với question/device_id/incident_id | Operator |

Các API device/check/history/incident/notification/audit cũ giữ nguyên contract.
Agent `/api/v2/chat` chỉ nhận internal token, không publish ra host.

## Kiểm chứng

Xem `docs/27_UNIFIED_VERIFICATION.md`. Bản E2E độc lập dùng project `netops-product-e2e`,
database/volume/subnet riêng và cổng 18130; không sửa stack đang dùng.
