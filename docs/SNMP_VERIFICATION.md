# Kết quả kiểm chứng SNMP — 04/12/2026

## Kết quả đã chạy

| Kiểm chứng | Kết quả |
| --- | --- |
| `.venv\Scripts\python.exe -m pytest -q` | **385 passed**, 97,75 giây; không bỏ qua test |
| `node --test tests/*.cjs` | **46 passed**, 0 failed |
| `node --check services/frontend/portal/snmp.js` | Đạt |
| Python compileall các module SNMP | Đạt |
| `git diff --check` | Đạt; Git chỉ nhắc chuyển LF/CRLF |
| SNMP Simulator trên Windows/Python 3.12 | **5 passed**, 26,37 giây |
| Simulator trên image production Linux/Python 3.13 | **5 passed**, 17,10 giây; container kiểm thử tự xóa |
| Docker Compose config/build | Đạt |
| Restore backup và migration PostgreSQL trên DB tạm UUID | Đạt; DB kiểm thử đã dọn |
| Triển khai API, worker, notify, monitor-MCP, admin-MCP | Đạt; API/admin-MCP có healthcheck đạt, các worker đang chạy |

Simulator kiểm tra bằng UDP thật: v2c và v3 SHA256/AES128 authPriv, system/model,
interface/counter64/speed/errors, MAC → bridge → ifIndex và VLAN/FDB mapping,
CPU/RAM/nhiệt độ chuẩn, credential sai, CIDR từ chối, ba endpoint đồng thời,
timeout sau dừng simulator, thay đổi operStatus và luồng collector → worker → DB → API.
Test rate riêng kiểm tra chênh lệch/thời gian, counter reset, wrap32 không mơ hồ,
multi-wrap không thể xác định, discontinuity và reboot.

Test backend kiểm tra test-before-save, RBAC, không chấp nhận secret trực tiếp,
không lộ tham chiếu qua evidence, giới hạn secret path, lease và revision fence,
snapshot/history pagination, cảnh báo cổng opt-in, SNMP/ICMP độc lập,
phục hồi, thông báo không lấy nhầm lỗi ICMP, AI và MCP đọc bằng chứng.
Regression cuối xác nhận đổi host/cấu hình đánh dấu snapshot cũ, không tái gán
cho trạng thái hiện tại. Đã bổ sung lần poll simulator thứ hai tăng counter thật
qua UDP, xác nhận worker lưu rate dương và giữ rate mẫu đầu là null (test riêng đạt).
Test giao diện kiểm tra empty/error/missing, escape HTML, sơ đồ logic cổng,
MAC, giá trị bandwidth, ngắt đường biểu đồ khi thiếu mẫu và mã lỗi cấu hình.

Lần regression đầu có 380 passed/1 failed: test rate limit dùng đồng hồ thật có thể
chạy qua ranh giới phút. Đã cố định clock trong đúng test đó, không đổi rate-limit
production, chạy lại nhóm liên quan và full suite đạt như bảng trên.

Các warning còn lại trên Windows thuộc Starlette/AnyIO và API deprecated của
PySMI/PySNMP/cryptography. Kiểm thử v3 authPriv thực tế vẫn đạt. Linux có warning
Starlette và quyền ghi pytest cache trong container tạm; không phải lỗi collector.

## Dữ liệu và triển khai thực

Backup trước thay đổi schema: `backups/pre-snmp-20261204.dump`, 142.545 byte,
SHA-256 `0ddff6ab57727ddd15b94bb40831aef1fbba828e324b52fb20fe2dece65fde5f`.
Backup nằm trong thư mục bị Git bỏ qua, không đưa dữ liệu vận hành vào tài liệu.

Restore PostgreSQL tạm: trước/sau migration đều có **7 devices, 1 api_user,
3.260 check_results, 1 incident**. Migration hoàn tất `0008_snmp`, bảng SNMP rỗng.
Database test được đặt tên UUID ngẫu nhiên; chỉ dọn sau khi xác nhận lần chạy này
đã tạo thành công. Database `netops` và volume hiện tại được giữ nguyên.

Sau deploy: `/health` trả `ok`, service `monitoring`, mode `production`.
Database: `0008_snmp`, **7 devices, 1 api_user, 3.308 check_results, 1 incident**
tại thời điểm kiểm tra; số phép đo tiếp tục thay đổi theo worker.
**0 snmp_profiles, 0 snmp_snapshots**: chưa có switch và secret thật được cấu hình.
Không có mục tiêu simulator trong dữ liệu sản phẩm.

API snapshot đã kiểm tra trên cả 7 mục tiêu với token nội bộ; request không xác thực
trả 401. `get_snmp` đã gọi thành công qua Streamable HTTP MCP thật ở cả monitor-MCP
và admin-MCP, trả snapshot rỗng đúng database đang có.
SHA-256 của các file `snmp.js`, `snmp-view.mjs`, `snmp.css`, `app.js`, `state.js`
được đối chiếu giữa host, filesystem trong container và nội dung HTTP phục vụ: trùng.
Sau bản sửa cuối đã đối chiếu lại hash, gồm cả `snmp_service.py` và `snmp_ai.py`.
Chi tiết runtime không chứa credential lưu tại `backups/snmp-runtime-verification.json`.
Không thay đổi số dịch vụ thường trực (10 dịch vụ như trước).

## Tài nguyên và giới hạn kết luận

Hai lần lấy mẫu `docker stats --no-stream`, **không có switch SNMP thật đang poll**:

| Tiến trình | Trước nâng cấp | Sau nâng cấp |
| --- | --- | --- |
| monitor-worker | CPU 0,29%; RAM 63,59 MiB | CPU 3,28%; RAM 63,05 MiB |
| monitor-api | CPU 0,19%; RAM 85,63 MiB | CPU 0,17%; RAM 83,66 MiB |

Đây là ảnh chụp tại hai thời điểm khác nhau, không phải benchmark so sánh tải.
Không kết luận tăng/giảm CPU từ hai mẫu này. Đã giới hạn concurrency/deadline/rows
và kiểm tra ba endpoint simulator đồng thời; chưa benchmark hàng trăm switch,
bảng MAC lớn hoặc lưu lượng SNMP kéo dài trên laptop.

Chưa có switch vật lý của trường để nghiệm thu ACL, đường UDP từ Docker Desktop,
khả năng MIB/vendor, counter động theo tải thực và độ chính xác VLAN trên từng model.
Simulator là bằng chứng tích hợp giao thức, không thay thế nghiệm thu thiết bị thật.

Chưa kiểm tra trực quan desktop/mobile hoặc thao tác browser thật: công cụ báo
`The browser access host is unavailable`, native pipe cũng không khả dụng.
Không có screenshot xác nhận thẩm mỹ/responsive; chỉ xác nhận render tự động,
cú pháp JS và tài nguyên HTTP đã triển khai.

Hướng dẫn sử dụng, cấu hình secret và các giới hạn chức năng:
[SNMP_MONITORING.md](SNMP_MONITORING.md).

## File thay đổi

- Collector, dữ liệu, API, AI: `services/monitoring/snmp_collector.py`,
  `snmp_service.py`, `snmp_api.py`, `snmp_ai.py` (mới).
- Model/migration: `services/monitoring/models.py`,
  `services/monitoring/migrations/versions/0008_snmp.py` (mới).
- Tích hợp: `services/monitoring/main.py`, `worker.py`, `incidents.py`, `notify.py`,
  `evidence.py`, `retention.py`, `ai_reader.py`, `mcp_server.py`, `admin_mcp.py`,
  `shared/data_access.py`.
- Giao diện: `services/frontend/portal/snmp.js`, `snmp-view.mjs`, `snmp.css` (mới),
  `app.js`, `network-views.js`, `state.js`, `portal.css`.
- Deploy/dependencies: `compose.yaml`, `.env.example`, `requirements.txt`,
  `requirements-dev.txt`.
- Test mới: `tests/test_snmp.py`, `test_snmp_service.py`, `test_snmp_simulator.py`,
  `test_snmp_migration.py`, `test_snmp_view.cjs`, `test_snmp_request.cjs`.
- Test cũ cập nhật hợp đồng tool/clock: `tests/test_monitoring_v2.py`,
  `tests/test_operations.py`.
- Tài liệu/kế hoạch: `README.md`, `docs/SNMP_MONITORING.md`, tài liệu này,
  `tasks/snmp-monitoring.md`. Giữ nguyên các kế hoạch đang mở khác.
