# Kết quả kiểm chứng Network Discovery & Device Inventory

Thực hiện ngày 04/12/2026 trên workspace `D:\Nam4\NETOPS_ASSISTANT`. Đây là kết quả chạy thật của mã đã triển khai; không nghiệm thu switch vật lý của trường và không đưa dữ liệu Simulator vào production.

## Kết quả cuối

| Kiểm tra | Kết quả thực tế |
|---|---|
| Toàn bộ Python regression `.venv/Scripts/python.exe -m pytest -q` | **398 passed**, 109 warnings, 109.91 giây |
| Toàn bộ JavaScript `node --test tests/*.cjs` | **49 passed**, 0 failed |
| Image Linux Python 3.13, discovery + SNMP Simulator + migration | **18 passed**, 109 warnings, 27.64 giây |
| SQLite migration từ schema thật trước discovery | Upgrade, downgrade giữ dữ liệu, re-upgrade đạt |
| PostgreSQL restore backup vào UUID database riêng | Migration giữ dữ liệu cũ; rollback/re-upgrade giữ asset discovery |
| PostgreSQL hai Worker claim đồng thời | Chỉ một job được nhận |
| PostgreSQL hai enrollment cùng asset đồng thời | Một target mới, yêu cầu còn lại trả existing; không nhân đôi |
| PowerShell exporter | AST parse đạt; fixture mock ARP lọc IP ngoài scope, fixture mock DHCP loại ClientId không phải MAC |
| Docker build | Thành công, dùng requirements production hiện có |
| Runtime API | `/health` OK; scopes/jobs/inventory trả 200 khi có quyền; inventory không xác thực trả 401 |
| MCP transport thật | `get_discovery` trên monitor-mcp và chatgpt-mcp đạt, trả 0 asset đúng với DB |
| Phục vụ frontend | Hash asset qua HTTP khớp file container và workspace |
| `compileall`, `node --check`, `git diff --check` | Đạt; Git có cảnh báo LF/CRLF thông thường |

Warnings đến từ các API deprecated của Starlette, PySMI/PySNMP và CFB trong cryptography; SNMPv3 authPriv thực vẫn qua regression. Các lỗi trung gian đã được xử lý: danh sách tool kỳ vọng được cập nhật cho get_discovery; lỗi đặt `.limit()` sau ScalarResult ở truy vấn chi tiết đã sửa; test Linux dùng interpreter mới sau cài dependency test để tránh cache đường dẫn chưa tồn tại. Không bỏ qua test để lấy kết quả xanh.

## Các tình huống được kiểm chứng

- ICMP loopback thực và SNMP Simulator qua UDP thực; source v2c/v3 authPriv, credentials sai, timeout và nguồn ngừng phản hồi.
- IP-MIB cả `ipNetToMedia` lẫn `ipNetToPhysical`; local IP/ifIndex/ifPhysAddress. Fixture `127.0.0.2 → 00:11:22:33:44:55 → switch → ifIndex 1 → VLAN 20` được lưu vào SQLite của test.
- Bật loại ifIndex uplink trong scope làm vị trí chuyển unknown và giữ danh sách uplink đã loại; cổng chia sẻ, nhiều vị trí và không có vị trí không bị báo là kết nối trực tiếp.
- LLDP local port số 7 với ifName Gi24 được ánh xạ sang ifIndex 1024, không nhầm 7 hoặc 24 thành ifIndex. Capability bridge/router là điều kiện loại uplink.
- IP-only được nâng thành MAC khi binding duy nhất xuất hiện; một MAC đổi IP vẫn cùng asset; IP trùng nhiều MAC không bị hợp nhất hoặc cấp quyền Monitoring.
- ICMP/PTR ở IP cũ không làm mới thời điểm hardware binding. Import cũ không thay thế dữ liệu mới. Quan sát âm không xóa asset hoặc mục tiêu Monitoring.
- Enrollment chỉ admin và phải `confirmed=true`; danh sách phát hiện không tự tạo target. Một phần tử sai làm rollback cả lô; retry cùng asset/IP/name không nhân đôi. IP đã đăng ký thay đổi chỉ báo cần duyệt.
- CIDR ngoài ALLOWED_NETWORKS, scope chồng lấn, quá số địa chỉ/concurrency, import ngoài scope/cũ/không xác nhận bị chặn. Thu hồi ALLOWED_NETWORKS có hiệu lực với scope đã lưu.
- Một task discovery chạy toàn hệ thống, lease hết hạn được ghi failed; cấu hình thay đổi trong lúc I/O làm kết quả bị hủy. Concurrency fixture đạt đúng giới hạn 2.
- API tìm IP/MAC/hostname, phân trang không trùng, AI và cả hai MCP chỉ đọc bằng chứng đã lưu. UI escape dữ liệu untrusted, hiển thị trạng thái chưa xác định và loại bỏ response muộn sau logout.

## Bảo toàn dữ liệu và triển khai

Backup trước migration: `backups/pre-discovery-20261204.dump`, **161199 bytes**, SHA-256:

```text
96d26f4662b5d8da4b61e3efbbc81c731c49a20263325e377495e5e91e333f5e
```

Restore kiểm thử vào database UUID do script tự tạo, không phải database `netops`. Bản restore có 7 devices, 3533 checks, 1 incident, 1 user, 0 SNMP profiles/snapshots. Sau migration số liệu này giữ nguyên. Chỉ trong bản clone, fixture tạo thêm 1 device để kiểm tra enrollment rồi toàn bộ UUID database được xóa. Script chỉ cleanup database mà chính lượt chạy đó tạo thành công.

Ngay trước deploy, snapshot chỉ đọc của production ghi nhận **7 devices**, **1 user**, **1 incident**, **3574 checks có id ≤13026**. Sau deploy:

| Dữ liệu | Kết quả |
|---|---|
| Alembic head | `0009_discovery` |
| Cấu hình 7 target | SHA-256 giữ nguyên `2d0f425df84843ba60735f975a0e8bbfa5906e62d8696ef6cd06905c0aec7a1c` |
| 3574 checks đã chụp trước deploy | SHA-256 giữ nguyên `a1033c16bb902ab4714c86ece9023b8bbaa883c489b897474052d3a1d9562009` |
| User / incident | 1 / 1 |
| Scopes / jobs / assets / discovery observations | **0 / 0 / 0 / 0** |

Monitoring tiếp tục ghi check mới bình thường; số 3574 là tập lịch sử được khóa cutoff để đối chiếu, không phải tổng check dừng tăng.

Đã cập nhật monitor-api, monitor-worker, monitor-notify, monitor-mcp và chatgpt-mcp trên Compose hiện có. Stack vẫn **10 dịch vụ thường trực**. Các dịch vụ có healthcheck báo healthy; worker/notify/monitor-mcp báo running và đã được kiểm tra chức năng riêng. Không thêm quyền Docker socket, không thay cấu hình tunnel và không tạo scope tự quét LAN.

Evidence máy đọc được, không chứa token/password:

- `backups/discovery-postgres-verification.json`
- `backups/discovery-runtime-before.json`
- `backups/discovery-runtime-after.json`
- `backups/discovery-linux-verification.log`
- `backups/discovery-linux-resources.json`

Các file backup/evidence nằm trong thư mục đã gitignore, không đưa vào image production.

## Tài nguyên thực đo

Docker Desktop có giới hạn RAM hiển thị 7.605 GiB. Đây là **mẫu tại thời điểm đo**, không phải so sánh hiệu năng có kiểm soát:

| Thời điểm | API CPU / RAM | Worker CPU / RAM |
|---|---|---|
| Trước discovery deploy, không có scope | 0.16% / 103.2 MiB | 0.51% / 64.45 MiB |
| Sau deploy, đang chạy verifier qua API container | 77.32% / 147.4 MiB | 0.79% / 64.55 MiB |
| Sau verifier kết thúc, không có scope | 0.19% / 84.36 MiB | 0.77% / 64.62 MiB |

Container test Linux tạm thời lấy **12 mẫu trong giai đoạn tests**, tách khỏi 4 mẫu cài dependency. CPU cao nhất quan sát **110.04%** (Docker tính tổng trên nhiều CPU), RAM cao nhất quan sát **203.4 MiB**. Con số gồm interpreter, pytest và SNMP Simulator, không phải riêng collector/Worker. Workload test có một scope loopback 6 IP và các fixture, không phải benchmark 1024 IP hoặc campus. Không có cơ sở khẳng định cải thiện CPU hoặc khả năng phục vụ hàng nghìn máy từ các mẫu này.

## Giới hạn còn lại

- Chưa kiểm chứng LAN/switch/DHCP vật lý của trường, VLAN/ACL/NAT/VPN thực. Đây nằm ngoài nghiệm thu được yêu cầu ở lượt này.
- Browser host và native pipe không kết nối được; chưa nghiệm thu giao diện trực quan/responsive bằng trình duyệt thật. Có test render/action/XSS/stale-response và kiểm tra asset HTTP đã deploy; không coi đó là kiểm thử thị giác.
- IPv4 discovery; chưa IPv6/NDP. DHCP hiện qua import/export chủ động, chưa connector tự thu thập liên tục. PowerShell được kiểm tra bằng mock; chưa chứng minh module/quyền DHCP thực. Chính sách Windows hiện chặn chạy file `.ps1` trực tiếp; fixture được đánh giá từ ScriptBlock trong tiến trình test, không thay ExecutionPolicy.
- Nhiều thiết bị dùng MAC ngẫu nhiên, spoof MAC, NAT, multi-NIC hoặc khác L2 domain không thể tự quy về một máy chắc chắn. MAC trùng khác scope được đánh dấu nghi trùng thay vì hợp nhất tự động.
- FDB không chứng minh direct attachment. Chưa CDP/vendor trunk MIB, chưa tự vẽ topology vật lý đầy đủ. Tên/loại/phòng/Internet không có bằng chứng vẫn chưa xác định.
- Chưa tự phân loại PC/điện thoại/OS từ DHCP fingerprints hoặc OUI. Router/switch hiện biết loại qua khai báo Monitoring của admin với nguồn rõ ràng.
- Inventory/observations giữ lâu dài; chưa retention/downsampling observations, chưa kiểm thử dung lượng/soak ở quy mô campus. Scope tối đa 16; chưa có chức năng xóa/merge scope hoặc merge asset thủ công.
- Enrollment mới dùng ICMP và IP xác nhận; chưa đăng ký hàng loạt profile SNMP. Khi IP đổi cần admin xem xét, không tự theo IP để mở rộng quyền.

## File đã thay đổi / thêm

| Nhóm | File |
|---|---|
| Schema / migration | `services/monitoring/models.py`, `services/monitoring/migrations/versions/0009_discovery.py` |
| Discovery | `services/monitoring/discovery_service.py`, `discovery_collector.py`, `discovery_worker.py`, `discovery_api.py`, `discovery_ai.py` |
| Tích hợp backend | `services/monitoring/main.py`, `worker.py`, `snmp_collector.py`, `ai_reader.py`, `mcp_server.py`, `admin_mcp.py` |
| Portal mới | `services/frontend/portal/discovery.js`, `discovery-dialogs.js`, `discovery-view.mjs`, `discovery.css` |
| Tích hợp portal | `services/frontend/portal/app.js`, `state.js`, `portal.css` |
| Docker | `compose.yaml` |
| Export / kiểm chứng | `scripts/export-discovery-evidence.ps1`, `verify-discovery-postgres.py`, `verify-discovery-linux.py`, `verify-discovery-runtime.py` |
| Tests | `tests/test_discovery.py`, `test_discovery_simulator.py`, `test_discovery_migration.py`, `test_discovery_view.cjs`, `test_monitoring_v2.py` |
| Tài liệu / kế hoạch | `README.md`, `docs/NETWORK_DISCOVERY.md`, `docs/NETWORK_DISCOVERY_VERIFICATION.md`, `tasks/network-discovery.md` |

Các task plan cũ không bị ghi đè. Backup và evidence vận hành không được đưa vào commit mã nguồn.
