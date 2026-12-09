# Checklist kiểm thử thực địa NETOPS_ASSISTANT — ba phòng máy

> **Cập nhật 05/12/2026, sau triển khai `4a5d753`:** image/schema đã đồng nhất ở `0010_lab_monitoring`; pilot thực địa hai IP `172.18.1.1` và `172.18.1.37` đã kiểm chứng discovery → inventory → enrollment → scheduler/API/history → UI desktop. [Biên bản và giới hạn](FIELD_TEST_RESULTS_2026-12-05.md). Scope/target thử đã tắt, allowlist hoàn trả. Các ô của kế hoạch ba phòng dưới đây chưa được đánh dấu thay cho nghiệm thu ba phòng; F03/F04, SNMP/port, sự cố và Telegram tại trường chưa được kiểm chứng đạt. Thêm kiểm tra mobile F09: ở Inventory 390px, yêu cầu scrollWidth không vượt clientWidth của trang.

Ngày lập: **05/12/2026 (UTC+7)**. Dựa trên [SYSTEM_CAPABILITY_AUDIT.md](SYSTEM_CAPABILITY_AUDIT.md), commit `2a37ed64206d0bb64eb8b462b20642a1aaf78e4d`.

**Trạng thái ban đầu: CHƯA GO cho bài thử đầy đủ ba phòng.** Runtime còn migration 0009, thiếu Lab/Identity Guard, chưa có LAN allowlist/SNMP/inventory thực địa. F03/F04 đã tái hiện và cần xử lý hoặc loại khỏi phạm vi nghiệm thu bằng quyết định rõ ràng. Tất cả ô bên dưới chưa được đánh dấu là hoàn thành tại trường.

Checklist là kế hoạch thao tác sau kiểm toán, không phải lệnh đã chạy hoặc quyền thay đổi hạ tầng. Chỉ lưu dữ liệu của thiết bị thật đã được cấp phép; fixture tổng hợp dùng trong DB cách ly riêng.

## 1. Phiếu phạm vi và người phụ trách

| Nội dung | Điền trước buổi thử |
| --- | --- |
| Ngày/khung giờ/bảo trì | … |
| Người cho phép kiểm thử/quản trị mạng | … |
| Người phụ trách NetOps / quan sát cảnh báo | … / … |
| Commit và image ID được chốt | … / … |
| Tên/ID database, đường dẫn backup đã kiểm chứng | … |
| Adapter vật lý của laptop, IPv4, source IP switch nhìn thấy | … |
| CIDR/VLAN được phép, địa chỉ loại trừ | … |
| Danh sách website được phép giám sát | … |
| Telegram test recipient và người xác nhận | … |
| Có cho phép gửi bằng chứng đã ẩn danh tới provider AI nào | … |

| Phòng thật | Số PC dự kiến | CIDR/VLAN | Switch/model/firmware | ifIndex phục vụ / uplink đã đối chiếu | SNMP / nguồn ARP-DHCP |
| --- | --- | --- | --- | --- | --- |
| Phòng 1: … | … | … | … | … | … |
| Phòng 2: … | … | … | … | … | … |
| Phòng 3: … | … | … | … | … | … |

- [ ] Có quyền quét và phạm vi bằng văn bản/người chịu trách nhiệm xác nhận; không suy CIDR được phép từ IP laptop.
- [ ] Nếu nhiều phòng cùng subnet, dùng scope chung phù hợp và membership/cổng được xác minh; không tạo scope chồng lấn.
- [ ] Biết đường quay về cấu hình cũ và ai được phép dừng thử. Không rút uplink/chặn mạng chung để tạo sự cố.
- [ ] Chọn 1–3 PC và một cổng access thử được phép trước khi mở rộng toàn phòng.

## 2. Các điều kiện chặn trước khi đưa hệ thống ra trường

### Đồng nhất bản triển khai — F01

- [ ] Backup PostgreSQL có checksum; chứng minh restore trên DB riêng, bảo toàn target/user/history hiện có.
- [ ] Chốt artifact từ revision được chọn; API/worker/notify/agent/LLM/MCP cùng bản mong muốn. Không dùng tag `latest` làm bằng chứng duy nhất.
- [ ] `alembic current` trong DB và `alembic heads` của image đều là `0010_lab_monitoring` hoặc revision đã được đánh giá thay thế; không chỉ đọc head repository.
- [ ] Có `lab_rooms`, `lab_memberships`, các cột identity của devices và target_host/revision của checks.
- [ ] Hash các module Lab/Identity Guard và frontend khớp revision; GET `/api/v2/lab/rooms` có auth trả 200.
- [ ] Kiểm tra lại dữ liệu cũ sau cập nhật; không tạo phòng/PC demo trong DB vận hành để làm đẹp giao diện.

### Định danh — F03/F04

- [ ] Regression: hai lỗi trước đổi IP + một lỗi sau đổi IP **không** được tạo chuỗi ba lỗi của identity hiện tại.
- [ ] Sau confirm IP mới chưa có phép đo mới, evidence/AI không trình bày check IP cũ là hiện tại; lịch sử vẫn còn và được ghi rõ.
- [ ] Incident cũ không tự được phục hồi bởi phép đo của cấu hình/identity khác mà không có quy tắc đã xác định.
- [ ] Regression: MAC A từng giữ IP một giờ trước, đã rời mạng; MAC B mới tại IP đó có thể được quản trị xác nhận đúng bằng chứng mà không kẹt 409 vô thời hạn.
- [ ] Không sửa DB thủ công/xóa history/nhập MAC giả để vượt guard trong buổi thử.
- [ ] Nếu các điểm này chưa đạt, không nghiệm thu đổi IP/DHCP reuse; pilot chỉ được mở với danh sách IP ổn định đã xác nhận và giới hạn ghi rõ.

## 3. Laptop, Docker và kết nối mạng — F02/F05/F08

- [ ] Laptop dùng nguồn điện; kiểm tra chính sách sleep, VPN, Wi-Fi/Ethernet và tuyến default theo quy định của trường.
- [ ] Subnet Docker không chồng CIDR/VLAN trường; xác minh đường đi từ chính container API/worker/tools, không chỉ ping từ Windows.
- [ ] Đặt allowlist đúng CIDR được phép, nhất quán tại API/worker/tools trong công việc cấu hình được phê duyệt riêng. Không thêm `0.0.0.0/0` để né lỗi.
- [ ] Chỉ bắt đầu scope khi admin đã hiểu bật scope cho phép worker quét tự động; loại trừ/giảm phạm vi theo khả năng phiên bản hiện tại.
- [ ] Có route và return path tới các VLAN cần đo; ACL/firewall cho đúng source/NAT IP nhìn thấy ở đích.
- [ ] Có DNS và outbound HTTPS cho website, Telegram/AI nếu nằm trong phạm vi thử; mất Internet của laptop phải được ghi riêng với kết quả LAN.
- [ ] Tài khoản admin/operator/viewer thật đã chuẩn bị; không chia sẻ token admin cho người xem.
- [ ] Nếu portal chỉ dùng trên laptop, giữ loopback. Nếu truy cập từ LAN, có HTTPS/cert tin cậy, secure cookie, Origin/proxy đúng và phạm vi truy cập được phép.
- [ ] `docker compose ps --all`: tiến trình ổn định; kiểm tra timestamp check mới để xác nhận worker sống, không chỉ `/health` hoặc trạng thái Up.
- [ ] Ghi CPU/RAM/free disk ban đầu; Docker VM và host còn dung lượng thực, không dùng số RAM của một container để đại diện toàn máy.

## 4. Chuẩn bị nguồn SNMP và định danh

- [ ] Ghi đúng model, firmware, MIB và account SNMP được cấp; ưu tiên v3 authPriv **SHA256/AES128** phù hợp collector hiện tại.
- [ ] Nếu dùng v2c được cho phép, hiểu community truyền không mã hóa; không đưa community/token vào screenshot, chat hoặc báo cáo công khai.
- [ ] Secret JSON đặt ở server/mount read-only với `secret_ref`; đúng tên file, schema, quyền đọc; không nhập mật khẩu SNMP vào frontend.
- [ ] Switch/router được khai báo đúng `target_kind`, `target_scope=network`, enabled, authorized; UDP port/ACL/source IP đúng.
- [ ] Chạy system test, sau đó kiểm chứng full snapshot IF/FDB/LLDP và OID tùy chọn; không coi system test qua là tất cả bảng đã đọc được.
- [ ] Chờ ít nhất **hai snapshot thành công cùng cấu hình** mới kiểm tra bps; đối chiếu với counter switch trong cùng khoảng đo.
- [ ] Chọn `watched_interfaces` đúng uplink/cổng thử; không chọn mọi cổng phòng như uplink cần báo lỗi.
- [ ] Xác minh bridge-port -> ifIndex -> tên cổng thật; ghi uplink, LAG, AP/switch nhánh, shared port. Không đồng nhất số ifIndex với số in trên mặt switch.
- [ ] PTR/DHCP hostname chỉ là quan sát; đối chiếu nhãn máy khi cần nhận diện vật lý.

Nếu switch chưa được phép bật SNMP:

- [ ] Chuyển phạm vi nghiệm thu sang ICMP/PTR + import ARP/DHCP thật + gán phòng thủ công.
- [ ] Chọn adapter **vật lý** đúng khi xuất host ARP; không dùng adapter Docker/WSL/VPN. Script có sẵn: `scripts/export-discovery-evidence.ps1`.
- [ ] Nếu lấy Windows DHCP lease, có module và quyền truy cập DHCP server; chỉ xuất đúng scope được phép.
- [ ] File có origin và timestamp kèm timezone; nhập trong 15 phút; đối chiếu IP/MAC và loại trùng/conflict trước enroll.
- [ ] Ghi rõ không nghiệm thu băng thông/trạng thái cổng/FDB mapping tự động khi thiếu nguồn này.

## 5. Kịch bản thử theo từng bước

Mỗi ca ghi thời gian UTC+7, target/asset/room ID, phép đo, nguồn, kết quả kỳ vọng, kết quả thực tế và đường dẫn ảnh/log đã che bí mật. Thực hiện từ pilot nhỏ rồi mới mở rộng.

| ID | Thao tác trên thiết bị/phạm vi đã cho phép | Kết quả cần quan sát | Bằng chứng/điều kiện đạt |
| --- | --- | --- | --- |
| FT01 | Đăng nhập viewer/operator/admin và đọc API/UI tương ứng | Viewer không quản trị/chạy phép đo; Operator không sửa target; Admin thao tác được trong scope | 401 khi không auth, 403 sai vai trò; cookie/CSRF được thực thi; không lưu token vào ảnh |
| FT02 | Tạo/bật một scope thử được cho phép, chạy job | Job queued/running rồi completed/partial/failed có lý do; không quét ngoài CIDR | Đếm addresses_probed, source, timestamp, lỗi switch; container network không được gọi là LAN vật lý |
| FT03 | Đối chiếu 1–3 PC đã biết với discovery | Có đúng IP; MAC/hostname chỉ xuất hiện khi có nguồn phù hợp | So với nhãn PC, DHCP/ARP/switch; máy chặn ICMP không bị kết luận tắt nguồn |
| FT04 | Admin enroll asset thật, sau đó gán vào phòng | Target ICMP authorized được tạo có xác nhận; membership được lưu; chu kỳ đo bắt đầu | Có check đúng host/revision; gán phòng riêng không tự enroll/cấp quyền |
| FT05 | Tạo ba room thật, số dự kiến và assignment đã đối chiếu | Đếm theo membership; không tự sinh PC bằng số dự kiến; mỗi asset thuộc đúng một room | Kiểm tra tổng theo phòng và toàn bộ inventory, kể cả unmonitored |
| FT06 | Gán/chuyển/bỏ gán một máy thử | Admin phải xác nhận; không xóa target/history khi bỏ gán; viewer không có quyền sửa | Reload giữ membership; chuyển sai/mơ hồ trả conflict và không ghi một phần |
| FT07 | Đo ICMP PC đang chạy, sau đó chặn ICMP hoặc ngắt NIC **chỉ PC thử** theo phương án được phép | Responsive -> no_response/unknown tùy lỗi; timestamp và mã lỗi đúng | Ghi trạng thái vật lý riêng. Không viết “tắt máy/mất Internet” chỉ vì không có Echo Reply |
| FT08 | Duy trì đủ 3 check định kỳ không đạt của PC thử, sau đó 2 check đạt | Một availability incident mở; acknowledge riêng; hồi phục sau ngưỡng | Ghi số check đúng identity, incident ID và thời gian; không dùng diagnostics riêng để thay check định kỳ |
| FT09 | Sau khi được cho phép gửi thử, kiểm tra Telegram mở/phục hồi ở recipient đã chỉ định | Notification pending -> sent, đúng tên/protocol/mã lỗi; người nhận xác nhận | Kèm notification ID/attempt/timestamp. `sent` không đồng nghĩa đã đọc; không phát tán tới nhóm ngoài phạm vi |
| FT10 | Theo dõi HTTPS website được cấp phép cùng PC LAN | Hai scope hoạt động đồng thời; biểu đồ ghi đúng loại độ trễ | HTTP(S) không gọi là ping RTT; timeout null không thành 0; 3xx không chứng minh trang đích dùng được |
| FT11 | Kiểm tra TCP, DNS server và TLS của dịch vụ thử phù hợp | TCP connect, DNS query và TLS verify được phân biệt; cert trust/hostname đúng | Port mở không ghi thành SQL/SSH login thành công; DNS lỗi không tự là server chết |
| FT12 | Thu hai snapshot switch thật, đọc trạng thái và traffic cổng | Admin/oper/speed/counter phù hợp CLI; bps hợp lý trong đúng khoảng đo | Không coi snapshot đầu null bps là lỗi; thiếu CPU/nhiệt/MIB phải để unknown |
| FT13 | Đối chiếu MAC một PC với FDB và cáp/cổng đã cho phép xác minh | Candidate đúng; uplink bị loại; shared/ambiguous không được xác nhận tùy tiện | Ghi nguồn switch/ifIndex/VLAN/thời gian và xác minh vật lý riêng; không rút uplink |
| FT14 | Đề xuất phân phòng rồi admin duyệt trên evidence mới | Chỉ candidate duy nhất, đúng tập cổng, không uplink mới được đề xuất | Evidence cũ/đổi cấu hình/digest sai phải bị từ chối; gán thủ công nếu không đủ nguồn |
| FT15 | Sau khi F03/F04 đã qua regression, đổi IP một PC thử bằng phương án DHCP được quản trị mạng cho phép | Guard chặn địa chỉ cũ, loại in-flight result; confirm đúng MAC/IP mới đưa unknown chờ đo | History giữ nguyên và tách identity; không mở incident mới bằng lỗi identity cũ |
| FT16 | Trong subnet thử cách ly được cấp phép, cho PC B dùng IP PC A đã rời mạng | Không tự nhận B là A; có luồng xác nhận/supersede binding thật đã kiểm chứng | Không kẹt binding stale vô thời hạn; không xóa/nhập dữ liệu giả để ép đạt |
| FT17 | Thử câu hỏi inventory/metric/SNMP, rồi AI phân tích bằng chứng đã cho phép gửi | Số liệu/nguồn/timestamp khớp DB; dữ liệu cũ và missing được nói rõ | Không chấp nhận RCA tự khẳng định; thử lại sau đổi identity; không đòi AI tổng hợp phòng khi chưa có tool phòng |
| FT18 | Đọc MCP theo đúng credential; nếu có phạm vi thử external tunnel thì kiểm tra client thực | Auth bị chặn khi thiếu/sai token; tool đọc không probe/ghi tùy ý | Đề xuất thay đổi chỉ pending; admin duyệt tại portal với mật khẩu/CSRF, không qua lời đồng ý trong chat |
| FT19 | Thử viewer, light/dark, màn hình nhỏ và phiên đăng nhập khác | Không lộ controls sửa; không giữ response của phiên/room cũ; có thông báo stale/backend lỗi | Ghi browser/version, width; kiểm tra thao tác keyboard cơ bản, không tuyên bố WCAG toàn diện |
| FT20 | Mở rộng từng phòng khi pilot đạt, quan sát đủ nhiều chu kỳ có PC không phản hồi | Worker không tụt lịch; UI/API usable; DB/history tăng phù hợp | Ghi số máy thực, T, concurrency, samples, CPU/RAM/disk; không dùng test loopback thay benchmark trường |

## 6. Đo tài nguyên và độ mới dữ liệu

Lấy mẫu trước thử, khi pilot nhỏ, khi mở từng phòng, khi có nhiều timeout, sau phục hồi và trước kết thúc. Chọn thời gian quan sát dựa trên số chu kỳ thực tế; ghi rõ thời lượng, không suy từ một snapshot.

| Mốc UTC+7 | Số target thật / protocol | T / timeout / concurrency | Tuổi check mới nhất và số mẫu thiếu | CPU container / host | RAM Docker / RAM host còn trống | DB / PGDATA / disk trống | API/UI và ghi chú |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Trước thử | … | … | … | … | … | … | … |
| Pilot nhỏ | … | … | … | … | … | … | … |
| Phòng 1 | … | … | … | … | … | … | … |
| Phòng 1+2 | … | … | … | … | … | … | … |
| Ba phòng | … | … | … | … | … | … | … |
| Timeout/phục hồi | … | … | … | … | … | … | … |
| Kết thúc | … | … | … | … | … | … | … |

- [ ] Dùng `docker stats --no-stream`, timestamp DB và số mẫu thực; không chỉ nhìn status online trên overview.
- [ ] Ghi ít nhất khoảng min/max và điều kiện tải của nhiều mẫu; CPU Docker 100% khoảng một CPU logical, không phải phần trăm toàn laptop.
- [ ] Xác nhận check mới tiến triển theo interval; room stale là `max(180 giây, 3T)`; evidence dùng xác nhận cần mới trong 900 giây.
- [ ] Với website, ghi HTTP status, TLS và check duration; không gộp latency khác protocol hoặc thay timeout bằng 0.
- [ ] Dự tính số check/ngày bằng `N × 86400 / T`, đo metric/SNMP/discovery/WAL riêng; không nhân dung lượng database nhỏ để cam kết số ngày vận hành.
- [ ] Có chính sách backup/retention/rotation trước soak test; chạy retention dry-run để review riêng, không tự prune dữ liệu trong buổi thử.

## 7. Điều kiện dừng và xử lý khi không đạt

- [ ] Dừng mở rộng nếu phát hiện quét ra ngoài CIDR được cho phép hoặc ảnh hưởng dịch vụ học tập.
- [ ] Dừng ca đổi IP/reuse nếu identity/history/incident bị gán sai hoặc kẹt 409; lưu bước tái hiện, không né bằng sửa DB.
- [ ] Dừng mở rộng khi age check vượt `max(180 giây, 3T)` kéo dài hoặc hàng đợi không tiến triển; kiểm tra worker/route/DB, không kết luận cả phòng tắt máy.
- [ ] Dừng khi OOM/restart bất thường/disk thiếu/notification lặp gây ảnh hưởng; ghi số liệu và thống nhất ngưỡng tài nguyên với người vận hành trước buổi thử.
- [ ] Khi UI timeout, kiểm tra history/backend trước khi chạy lại; lưu ý budget UI 15 giây đối với diagnostics thường.
- [ ] Nếu thiếu SNMP/MIB, ghi “chưa có nguồn/không tương thích”, không sinh số liệu hoặc suy băng thông từ ping.
- [ ] Nếu nghi lỗi credential/secret lộ, ngừng chia sẻ artifact chứa bí mật và xử lý theo quy trình trường; không đưa token vào chat/debug output.

## 8. Kết thúc buổi thử và quyết định nghiệm thu

- [ ] Hoàn trả đúng các NIC/firewall/DHCP/cổng thử đã thay đổi; người quản trị mạng xác nhận.
- [ ] Dừng/giảm discovery scope thử theo lịch được thống nhất, giữ nguyên dữ liệu thật làm bằng chứng.
- [ ] Xác nhận các máy thử trở lại phản hồi, incident phục hồi đúng identity; kiểm tra notification cuối với người nhận.
- [ ] Lưu image/commit/schema, scope được phép, room/asset/target ID, ảnh/log đã che bí mật, timestamp và bảng tài nguyên.
- [ ] Ghi riêng số máy vật lý đối chiếu, số phát hiện, số có MAC/hostname, số mapping đã xác minh, số enroll và số đo được; giải thích thiếu từng nhóm, không đưa tỷ lệ hoàn thành tùy ý.
- [ ] Tách kết quả đọc mã, mock/simulator, loopback, DB/browser tạm và hạ tầng trường; không chuyển kết quả simulator thành kết quả switch thật.
- [ ] Chốt từng ca: **Đạt / Không đạt / Chưa kiểm thử / Không áp dụng**, kèm điều kiện và bằng chứng.

| Quyết định cuối | Điều kiện |
| --- | --- |
| Cho phép pilot cơ bản | Image/schema đúng; CIDR/route/permission hợp lệ; nhóm IP ổn định, enrollment/membership được đối chiếu; sai lệch identity được xử lý hoặc giới hạn rõ; dữ liệu mới và tài nguyên ổn định |
| Cho phép nghiệm thu đủ ba phòng | Pilot đạt; F03/F04 regression đạt; cả ba phòng có dữ liệu thật, nguồn định danh/cổng được đối chiếu; các ca nằm trong phạm vi đã thử; độ mới và tài nguyên có số đo |
| Chỉ nghiệm thu không SNMP | Chỉ nhận ICMP/PTR/import/gán phòng thủ công và cảnh báo khả dụng; loại traffic/interface/FDB khỏi kết luận |
| Chưa chấp nhận | Còn thiếu module/schema/permission; sai identity/history; dữ liệu không tiến triển; thiếu bằng chứng hoặc ảnh hưởng mạng học tập |

Người vận hành: … — Quản trị mạng: … — Thời điểm quyết định UTC+7: … — Phạm vi/ngoại lệ còn lại: …
