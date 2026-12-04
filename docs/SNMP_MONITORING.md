# SNMP Monitoring

## Phạm vi và kiến trúc

Tính năng mở rộng sản phẩm hiện có: PySNMP → worker hiện tại → PostgreSQL → API,
portal Hạ tầng mạng, AI và hai MCP chỉ đọc. Không có dịch vụ/container thường trực mới.
Không discovery toàn mạng, không quản lý phòng máy đầy đủ, không điều khiển máy tính,
không có SNMP SET. `room` là thông tin nhóm do quản trị viên khai báo.

Polling SNMP độc lập lịch ICMP/TCP/HTTP. Worker có tối đa `SNMP_CONCURRENCY=2`
tác vụ SNMP mặc định, cấu hình 1–16; ICMP giữ cơ chế và giới hạn cũ. Lease dùng
PostgreSQL `FOR UPDATE SKIP LOCKED`; kết quả bị loại nếu cấu hình, host hoặc lease
đã thay đổi. Mỗi lần poll có deadline, timeout mỗi request, giới hạn hàng mỗi bảng.
Engine/UDP transport đóng trong `finally`.

`snmp_profiles` giữ cấu hình và tên tham chiếu secret; `snmp_snapshots` giữ lịch sử
interface/counter/rate/MAC theo snapshot, kèm thời điểm, phiên bản cấu hình và host
tại lúc đo. `snmp_signals` giữ chuỗi trạng thái cảnh báo. Chọn JSON snapshot để lưu
được dữ liệu MIB tùy khả năng thiết bị mà không thêm bảng theo vendor. Đổi lại,
truy vấn phân tích xuyên nhiều interface chưa tối ưu bằng bảng time-series riêng.

Migration `0008_snmp` bổ sung bảng và `incidents.source`, đổi unique index thành
`(device_id, source)` cho sự cố đang mở. Sự cố cũ nhận nguồn `availability`.
Rollback giữ bảng/cột additive và dữ liệu; từ chối rollback nếu một thiết bị có
nhiều nguồn sự cố đang mở vì index cũ không biểu diễn được trạng thái này.

## Dữ liệu và cách tính

| Dữ liệu | Nguồn |
| --- | --- |
| Tên, mô tả, object ID, uptime | SNMPv2-MIB system |
| Model chassis | ENTITY-MIB, entPhysicalClass=chassis |
| Interface, admin/oper, speed, errors/discards | IF-MIB, ifTable/ifXTable |
| MAC → bridge port → ifIndex | BRIDGE-MIB |
| MAC/FDB và ánh xạ VLAN hiện tại | Q-BRIDGE-MIB |
| CPU | HOST-RESOURCES-MIB hrProcessorLoad, trung bình các CPU được trả về |
| RAM | HOST-RESOURCES-MIB hrStorageRam, allocation unit/size/used |
| Nhiệt độ | ENTITY-SENSOR-MIB celsius, scale/precision, operStatus=ok |

Không đoán model từ chuỗi mô tả, không đoán VLAN bằng FDB ID, không đoán CPU/RAM
từ OID khác vendor. Không hỗ trợ/không có dữ liệu được giữ rỗng/null.

Băng thông: `(octets_mới - octets_cũ) × 8 / số_giây`. Ưu tiên Counter64; Counter32
chỉ tính khi tốc độ và khoảng đo loại trừ khả năng tràn nhiều vòng. Counter giảm
chỉ được coi là một vòng tràn khi ở gần hai biên và không vượt tốc độ cổng.
Các trường hợp mơ hồ trả null. Uptime giảm, discontinuity đổi/thiếu, nhận diện
interface/tốc độ đổi, cấu hình/host đổi hoặc snapshot trước thất bại đều bỏ baseline.
Mẫu đầu không có rate. Đây là tốc độ trung bình trong khoảng đo, không phải capture
gói tin. Snapshot có cờ `current_configuration`: giao diện chỉ trình bày cổng/rate
của cấu hình và host hiện tại; AI/MCP phân biệt rõ lịch sử thuộc cấu hình cũ.
Không thể phát hiện mọi kiểu reset counter âm thầm nếu thiết bị cung cấp
uptime/discontinuity sai. Với cổng 1Gbps dùng Counter32, polling 60 giây có thể không
đủ để loại trừ nhiều vòng tràn: dùng Counter64 hoặc giảm chu kỳ khi thích hợp.

`in_errors`, `out_errors`, discards là counter tích lũy, không phải số lỗi mỗi giây.
Snapshot thất bại không bị thay bằng giá trị 0. Biểu đồ ngắt đoạn ở mẫu thiếu.

## Thiết lập switch thật

1. Trên switch/router: tạo tài khoản SNMP **chỉ đọc** với SNMPv3 authPriv,
   SHA256 và AES128; ACL chỉ cho phép IP máy chạy worker. Cú pháp lệnh phụ thuộc
   model/firmware nên cần dùng tài liệu chính hãng của thiết bị. Bật IF-MIB,
   ifXTable và BRIDGE/Q-BRIDGE nếu được hỗ trợ. Chỉ dùng v2c khi thiết bị bắt buộc.
2. Cấu hình `MONITOR_ALLOWED_NETWORKS` trong `.env` bằng CIDR mạng quản trị thực tế.
   Docker phải có đường tới VLAN quản trị và được phép UDP 161 cả chiều phản hồi.
   Với Docker Desktop, ACL phía switch cần dùng địa chỉ nguồn mà switch thực sự thấy.
3. Tạo thư mục `data/snmp-secrets` trên host. Tạo file JSON riêng cho mỗi tham chiếu,
   ví dụ `campus-core.json`. File v3 có các khóa `username`, `auth_key`, `priv_key`;
   hai khóa bí mật tối thiểu 8 ký tự. File v2c có khóa `community`.
   Điền giá trị thật trực tiếp ở server bằng công cụ quản lý secret/editor phù hợp;
   không dán chúng vào chat, frontend, log hoặc lệnh lưu trong shell history.
   Giới hạn quyền NTFS/POSIX cho quản trị viên và runtime Docker. File được mount
   read-only vào API và worker, không mount vào AI/MCP. Đây là server secret-file
   reference, không phải cơ chế mã hóa file at rest của ứng dụng.
4. `SNMP_SECRETS_PATH` mặc định `./data/snmp-secrets`, có thể chỉ tới secret directory
   được quản lý bên ngoài repository. `data/` bị Git và Docker build context bỏ qua.
   Container đọc tại `/run/secrets/snmp`; `SNMP_SECRET_DIR` dành cho chạy Python trực tiếp.
5. Chạy `docker compose up -d --build --wait`. Không xóa volume PostgreSQL.
6. Vào **Hạ tầng mạng**, thêm/chọn Router hoặc Switch có host thật, phạm vi network,
   bật và cấp phép. Phép đo ICMP/TCP hiện tại vẫn giữ riêng.
7. Bấm **SNMP → Cấu hình SNMP**. Chọn v3, nhập tên tham chiếu `campus-core`
   (không đuôi `.json`), cổng UDP, chu kỳ và phòng máy nếu cần.
   Context v3 thường để trống; chỉ điền khi switch yêu cầu.
8. Chọn **Kiểm tra kết nối**, sau đó **Kiểm tra & lưu**. Backend kiểm tra lại trước
   khi lưu cấu hình đang bật. Nếu cần dừng polling khi switch lỗi, bỏ chọn Bật polling
   rồi lưu; thao tác dừng không yêu cầu thiết bị đang phản hồi.
9. Chờ hai chu kỳ hợp lệ để có băng thông. Chọn cổng trên sơ đồ logic để xem biểu đồ.
   Chỉ nhập ifIndex uplink/cổng quan trọng vào danh sách cảnh báo; mặc định rỗng.

SNMPv3 hiện hỗ trợ cố định SHA256/AES128 authPriv. Chưa hỗ trợ tổ hợp auth/priv khác,
SNMP proxy, contextEngineId tùy chỉnh hoặc switch chỉ cho truy vấn v1. Simulator dùng
context `lab`; không dùng giá trị này cho switch thật trừ khi thiết bị yêu cầu.

## Cảnh báo và bằng chứng

Ba lần SNMP lỗi liên tiếp mở sự cố nguồn `snmp`; hai lần thành công phục hồi.
Cổng được chọn, admin=up và oper=down/lowerLayerDown dùng nguồn `snmp:if:<index>`.
Hai lần oper=up phục hồi. Admin-down, trạng thái thiếu hoặc poll lỗi không phải bằng
chứng link phục hồi; các khoảng này ngắt chuỗi xác nhận cổng. Cổng không chọn không
phát cảnh báo. Lỗi cổng chưa bao gồm ngưỡng tỷ lệ lỗi/discard hoặc utilization.

Sự cố SNMP/cổng và ICMP có thể cùng tồn tại, không tự đóng lẫn nhau. Dùng hàng đợi
Telegram, xác nhận sự cố và Audit Log hiện tại. Thông báo SNMP không lấy nguyên nhân
từ CheckResult ICMP. Cổng đã ngừng theo dõi không được tự coi là phục hồi; sự cố cũ
vẫn là bằng chứng lịch sử cần quản trị viên xem xét.

AI đọc snapshot đã lưu: chọn thiết bị ở ngữ cảnh, hỏi “SNMP cổng mạng”,
“Băng thông ifIndex 24” hoặc “Lịch sử băng thông ifIndex 24”. Trả tối đa 10 snapshot,
24 cổng mỗi snapshot; nêu giờ đo, giá trị thiếu và chưa xác định nguyên nhân gốc.
MCP thường và MCP quản trị có `get_snmp(device_id, limit=2, before_id=None)`.
Không có tool thay đổi cấu hình SNMP hoặc gửi SET; phê duyệt quản trị cũ giữ nguyên.

## API

| Endpoint | Quyền | Chức năng |
| --- | --- | --- |
| GET `/api/v2/devices/{id}/snmp` | viewer+ | Snapshot mới nhất, phân trang `before_id`, `limit` 1–100 |
| GET `/api/v2/devices/{id}/snmp/config` | admin | Cấu hình với tham chiếu, không có giá trị secret |
| POST `/api/v2/devices/{id}/snmp/test` | admin | GET system thật, không lưu cấu hình/snapshot |
| PUT `/api/v2/devices/{id}/snmp/config` | admin | Kiểm tra và lưu cấu hình; audit, revision fence |

Input: `version`, `context_name`, `secret_ref`, `port`, `interval_seconds`,
`timeout_seconds`, `deadline_seconds`, `max_rows`, `enabled`, `watched_interfaces`,
`room`. Cookie session dùng CSRF hiện có. Toàn bộ DNS answer phải nằm trong CIDR;
sau kiểm tra chỉ dùng IP đã chốt, không resolve lại lúc kết nối.
Lỗi chỉ trả mã kiểm soát; không trả exception thô chứa thông tin xác thực.

## Kiểm thử và bảo trì

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
node --test tests/*.cjs
```

`test_snmp_simulator.py` tự tạo file/secret/database tạm, khởi động snmpsim trên ba
cổng UDP loopback và dừng ở teardown. Không dùng database sản phẩm, không seed mục
tiêu giả. Không đóng gói simulator/test trong image production. `pysmi` chỉ là
dependency kiểm thử mà snmpsim cần khi chạy. Retention hiện tại bao gồm snapshot
SNMP; mặc định dry-run, dùng quy trình bảo trì hiện có trước khi xóa lịch sử.

Giới hạn hiện tại: deadline mặc định 12 giây có thể cần tăng với switch nhiều cổng,
VLAN hoặc link chậm; tăng đồng thời interval. Walk vượt giới hạn trả lỗi thay vì
coi bảng cắt ngắn là đầy đủ. Lịch sử API trả toàn snapshot; chưa downsample, chưa
có truy vấn time-series đa switch hay export riêng. MAC snapshot không phải chứng
minh kết nối vật lý hoặc địa chỉ IP của máy tính. Cần nghiệm thu từng model switch.

## Thư viện và giấy phép

Production dùng [PySNMP](https://github.com/pysnmp/pysnmp) 7.1.26, BSD-2-Clause,
và cryptography 50.0.2, Apache-2.0 OR BSD-3-Clause. Kiểm thử dùng
[snmpsim](https://github.com/lextudio/snmpsim) 1.2.2 và PySMI 1.6.2, BSD-2-Clause.
Thông tin license đối chiếu metadata các gói đã cài. Không sao chép/tích hợp mã
[LibreNMS](https://github.com/librenms/librenms) hoặc
[Netdisco](https://github.com/netdisco/netdisco). Giữ license notices của thư viện
trong các bản phân phối phụ thuộc.

Kết quả chạy và giới hạn nghiệm thu: [SNMP_VERIFICATION.md](SNMP_VERIFICATION.md).
