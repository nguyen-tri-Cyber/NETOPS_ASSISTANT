# Network Discovery & Device Inventory

## Vận hành

Portal có hai mục **Network Discovery** và **Device Inventory**. SNMP Monitoring và Monitoring Engine hiện có được giữ nguyên. Không có container thường trực mới, không thêm thư viện production.

1. Admin mở Network Discovery → Thêm dải mạng, nhập CIDR IPv4 canonical thuộc `MONITOR_ALLOWED_NETWORKS` / `ALLOWED_NETWORKS`. Mỗi scope tối đa 1024 địa chỉ, không chồng lấn scope khác. Chọn rõ LAN vật lý hoặc mạng kiểm thử.
2. Chọn router/switch nguồn đã được cấp phép, bật và cấu hình SNMP thành công. Router nguồn ARP có thể nằm ngoài CIDR khám phá nhưng vẫn phải thuộc ALLOWED_NETWORKS. Chỉ thu thập các nguồn được admin chọn.
3. Điền ifIndex uplink đã xác minh nếu cần. LLDP có capability bridge/router và local port ID khớp duy nhất ifName/ifAlias cũng được dùng để loại uplink. Không coi số LLDP local port là ifIndex.
4. Lưu scope đã bật cho phép Worker tự động quét theo lịch. Có thể Quét ngay hoặc tạm dừng bằng cấu hình scope. Lịch sử tác vụ hiển thị phần đã xử lý và lỗi từng nguồn. Tắt scope trong lúc quét làm kết quả bị hủy khi hoàn tất; yêu cầu mạng đã gửi không thể thu hồi.
5. Mở Inventory, chọn phạm vi hoặc tìm IP/MAC/hostname. Xem Asset để đọc lịch sử nhận diện/IP và nguồn bằng chứng. Dữ liệu im lặng, dữ liệu cũ và máy đã đăng ký vẫn tồn tại.
6. Admin chọn tối đa 100 asset, mở **Xác nhận thiết bị**, xem IP/MAC và đặt tên mục tiêu, tích xác nhận quyền giám sát. Toàn bộ lô được ghi trong một transaction. Chỉ lúc này mới tạo target ICMP `authorized=true` trong Monitoring.

Chưa có scope nào được tạo sẵn trong production. Việc triển khai không tự cho phép quét mạng của trường.

## Nguồn bằng chứng và giới hạn mạng

| Nguồn | Có thể xác nhận | Không xác nhận |
|---|---|---|
| ICMP echo | IP có/không có phản hồi ở lần thử cụ thể, RTT nếu có | Danh tính MAC, Internet hoặc nguyên nhân không phản hồi |
| PTR DNS | Tên được resolver trả về cho IP | Tên thật của máy, quyền sở hữu, liveness |
| SNMP IP-MIB | Binding IPv4–MAC được thiết bị mạng cung cấp, nguồn router/switch, ifIndex bảng ARP | Thiết bị đang online tại thời điểm đọc cache |
| SNMP bridge FDB / Q-BRIDGE | MAC học trên bridge port → ifIndex, VLAN khi có mapping FDB/VLAN | Kết nối trực tiếp, vị trí phòng máy, chủ sở hữu |
| SNMP sysName / sysObjectID / địa chỉ local | Giá trị thiết bị trả về, MAC local khi IP-MIB/IF-MIB hỗ trợ | Loại thiết bị suy từ tên hãng hoặc chuỗi hostname |
| ARP host / DHCP import | Quan sát cache/lease có nguồn, thời điểm và người nhập | Liveness hiện tại, MAC được xác thực chống giả mạo |

Phân loại router/switch đã biết có `classification_source=admin.monitored_inventory`; các client chưa có bằng chứng đủ mạnh vẫn là `unknown`. Không dùng OUI để đoán PC, điện thoại hoặc hãng/OS. Tên DHCP và PTR bất đồng được giữ thành danh sách ứng viên, không chọn tùy tiện.

Docker Desktop đặt interface container trong mạng ảo; Worker không đọc `/proc/net/arp`, `ip neigh` hoặc cache của container để gán danh tính cho LAN vật lý. CIDR trùng mạng Docker khai báo trong Compose, hoặc loopback, chỉ được chấp nhận nếu scope ghi rõ `test_network`. Đây là phân biệt ngữ cảnh, không phải giải pháp vượt qua NAT/firewall/VPN. Kết nối SNMP/ICMP tới LAN vẫn cần routing, ACL và firewall cho phép.

Nguồn: [Docker Desktop networking](https://docs.docker.com/desktop/features/networking), [networking how-tos](https://docs.docker.com/desktop/features/networking/networking-how-tos/), [IP-MIB RFC 4293](https://www.rfc-editor.org/rfc/rfc4293.html), [IF-MIB RFC 2863](https://www.rfc-editor.org/rfc/rfc2863.html). Tái sử dụng collector PySNMP hiện có; không tích hợp LibreNMS/Netdisco.

## Windows ARP / DHCP tùy chọn

`scripts/export-discovery-evidence.ps1` chỉ xuất bằng chứng khi admin chạy chủ động, không cài agent/service, không quét hoặc gọi API. Chạy trên máy có quyền đọc dữ liệu tương ứng, chọn interface vật lý đang Up rõ ràng. Script từ chối adapter Docker/WSL/ảo và IP ngoài CIDR; không ghi đè file đã tồn tại.

```powershell
# Thay CIDR, interface và đường dẫn bằng giá trị được cho phép thực tế.
.\scripts\export-discovery-evidence.ps1 -Cidr <CIDR> -InterfaceIndex <ifIndex> -OutputPath <new-file.json>

# Khi có module DHCP và quyền đọc DHCP server Windows:
.\scripts\export-discovery-evidence.ps1 -Cidr <CIDR> -DhcpServer <server> -DhcpScopeId <scope-ip> -OutputPath <new-file.json>
```

Trong Network Discovery → Nhập ARP/DHCP, chọn file, kiểm tra nguồn/thời điểm và tự xác nhận dữ liệu thuộc LAN được phép. File phải được nhập trong 15 phút. Có thể nhập JSON array các object `{ip, mac, hostname?}` bằng tay từ nguồn thật; không nhập dòng giả để làm đẹp giao diện. DHCP có ClientId không phải MAC 6 byte bị bỏ qua. Chưa có connector tự đăng nhập DHCP server hay cơ chế thu thập liên tục từ Windows.

## Định danh và vị trí

- MAC chuẩn hóa unicast 6 byte là identity trong một scope. IP-only là danh tính tạm thời; được nâng thành MAC khi một binding duy nhất xuất hiện. Không tự hợp nhất hai MAC khác nhau cùng IP.
- MAC đổi IP vẫn cùng asset, giữ lịch sử IP. Một MAC được thấy ở nhiều IP trong cùng lô hoặc IP có các binding cạnh tranh sẽ bị đánh dấu xung đột. Binding cạnh tranh gần đây được giữ thận trọng trong cửa sổ 15 phút.
- MAC lặp giữa scope được trả về `possible_duplicate_asset_ids`; không tự hợp nhất vì có thể khác miền L2, spoofing hoặc MAC được tái sử dụng. Multi-NIC chưa tự gom thành một máy.
- ICMP/PTR ở IP cũ không làm mới `ip_observed_at` của binding MAC. Quan sát nhập cũ hơn không thay thế bằng chứng mới hơn. FDB refresh chỉ cập nhật vị trí và lịch sử FDB, không làm mới IP binding hoặc giả lập liveness.
- `candidate`: chỉ còn một vị trí qua FDB, vẫn chưa chứng minh kết nối trực tiếp. `shared_port`: cổng học nhiều MAC, có thể là AP/uplink/switch trung gian. `ambiguous`: nhiều cổng/switch cạnh tranh. `unknown`: thiếu nguồn, dữ liệu không khớp hoặc chỉ còn uplink bị loại. `direct_attachment_verified` luôn false.
- FDB ID không được coi là VLAN ID. Không suy uplink chỉ từ speed/alias/tên cổng. LLDP workstation không bị coi là uplink mạng. Không hỗ trợ CDP/vendor trunk MIB hoặc suy topology đầy đủ trong phiên bản này.
- Đăng ký Monitoring dùng IP admin xác nhận. Nếu IP asset đổi, target cũ giữ nguyên và UI báo cần duyệt; không tự mở rộng quyền sang IP mới. IP đã có trong Monitoring được yêu cầu xem lại thay vì tự cấp quyền cho target cũ chưa authorized. Asset offline vẫn được giữ.

## Kiến trúc và giới hạn tài nguyên

Migration `0009_discovery` thêm `discovery_scopes`, `discovery_jobs`, `inventory_assets`, `discovery_observations`. Không sửa/xóa target, check, incident, user hoặc SNMP snapshot cũ. Downgrade giữ bảng discovery để rollback/re-upgrade không xóa lịch sử.

Worker hiện có chạy thêm một task discovery độc lập với các slot ICMP/SNMP monitoring. PostgreSQL advisory transaction lock và unique active slot bảo vệ giữa nhiều process; không giữ lock/transaction qua network I/O. Lease hết hạn được ghi failed; kết quả muộn hoặc cấu hình/ủy quyền nguồn đã thay đổi không được ghi như kết quả hiện tại.

| Giới hạn | Giá trị |
|---|---|
| Scope lưu | 16, IPv4, không chồng lấn, CIDR bất biến |
| Địa chỉ mỗi scope | ≤1024; `.hosts()` loại network/broadcast trừ /31 và /32 |
| ICMP đồng thời | 1–32, mặc định 8 |
| Timeout ICMP | 0.2–3 giây; PTR ≤1 giây chờ, resolver OS có thể hoàn tất nền |
| Toàn bộ lượt quét | 180 giây; trả partial nếu hết hạn |
| SNMP nguồn mỗi scope | ≤16, đọc đồng thời 2; giữ timeout/deadline/max_rows của SNMP profile đã giới hạn |
| Lease discovery | 240 giây; một job running toàn hệ thống |
| Lịch tự động | 300–604800 giây; mặc định 3600 |
| Inventory | ≤10000 asset / scope; không tự xóa khi không phản hồi |
| Nhập ARP/DHCP | ≤1024 hàng, thời điểm có timezone, trong 15 phút |
| Xác nhận Monitoring | ≤100 asset/lô, atomic; retry cùng asset/IP/name idempotent |
| Phân trang | inventory/history/jobs tối đa 100; MCP tối đa 50 |

Lịch sử observations được giữ lâu dài, chưa có downsampling hay giới hạn dung lượng tổng. Admin cần theo dõi dung lượng PostgreSQL và backup; dữ liệu chưa được benchmark ở quy mô campus/10.000 asset. Rate limit, RBAC và CSRF kế thừa API hiện tại. Chỉ admin thay đổi discovery/enrollment, viewer/operator đọc bằng chứng.

## API và AI/MCP

| Method / đường dẫn dưới `/api/v2` | Chức năng |
|---|---|
| GET /discovery/scopes | Phạm vi, lịch, giới hạn và cảnh báo ngữ cảnh mạng |
| POST /discovery/scopes | Tạo phạm vi và lịch được admin cho phép |
| PUT /discovery/scopes/{id} | Sửa lịch/nguồn/uplink, tạm dừng; CIDR bất biến |
| POST /discovery/scopes/{id}/jobs | Enqueue, trả cùng job đang queued/running khi retry |
| GET /discovery/jobs | Job và lỗi thực; `limit`, `before_id` |
| POST /discovery/scopes/{id}/evidence | Import source `host.arp` / `dhcp.lease`, origin, observed_at, physical_lan_confirmed=true, rows |
| GET /inventory | `limit`, `before_id`, `scope_id`, `search` theo IP/MAC/hostname |
| GET /inventory/{asset_id} | Nhận diện và observations/IP history, phân trang |
| POST /inventory/enroll | `{confirmed:true, items:[{asset_id,ip,name}]}`; tạo ICMP authorized khi admin xác nhận |

OpenAPI ở `/docs` cung cấp schema input. Enrollment lỗi trả 409 nếu IP thay đổi, xung đột, binding quá 15 phút, target/tên đã tồn tại hoặc asset đã đăng ký theo cấu hình khác; cả lô rollback. 403 khi CIDR bị thu hồi khỏi ALLOWED_NETWORKS. Không có SNMP SET, scan hoặc enroll trong tool AI/MCP.

Cả monitor MCP và admin MCP có `get_discovery(limit=20,before_id?,scope_id?,asset_id?)`, chỉ đọc PostgreSQL. Với asset_id, cursor phân trang observations; không có asset_id thì phân trang assets. Tool cho phép đọc cả asset chưa xác nhận; điều đó không cấp quyền monitoring. Admin catalog có mục discovery.

Chat trong portal nhận các câu như “discovery”, “kiểm kê”, “inventory asset 12”, “discovery asset 12 before_id 100”. Trả bằng chứng/cursor đã lưu và giới hạn, không gọi LLM để suy diễn giá trị chưa có, không tự chạy quét. Mở file kiểm chứng bên dưới để xem kết quả chạy thực tế.

## Kiểm chứng

Xem [NETWORK_DISCOVERY_VERIFICATION.md](NETWORK_DISCOVERY_VERIFICATION.md). Các script kiểm chứng chỉ dùng môi trường cô lập: `verify-discovery-postgres.py` restore vào UUID database riêng; `verify-discovery-linux.py` gắn tests read-only và dùng SQLite/loopback trong container tạm tự xóa.
