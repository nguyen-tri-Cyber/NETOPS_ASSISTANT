# Kiểm toán khả năng thực tế của NETOPS_ASSISTANT

> **Cập nhật sau kiểm toán, 05/12/2026:** Docker đã được cập nhật riêng lên commit `4a5d753`, schema thực tế `0010_lab_monitoring`. Pilot LAN thật trên đúng hai IP được cho phép đã qua discovery, enrollment, scheduler/history và UI desktop; phát hiện F09 tràn Inventory mobile. Xem [kết quả thực địa](FIELD_TEST_RESULTS_2026-12-05.md). Nội dung bên dưới giữ snapshot kiểm toán ban đầu: F01 đã được xử lý trong lần triển khai sau đó; F02 chỉ mới kiểm chứng kết nối hai IP, còn thiếu SNMP/ba phòng; F03/F04 chưa được sửa. Hai mục tiêu/scope thử đã tắt và allowlist đã hoàn trả.

Ngày kiểm toán: **05/12/2026**, múi giờ **UTC+7**. Repository: `D:\Nam4\NETOPS_ASSISTANT`.

Commit được kiểm toán: `2a37ed64206d0bb64eb8b462b20642a1aaf78e4d` — `docs: document Lab Monitoring MVP, operations, validation, and changelog`. Working tree sạch khi bắt đầu. Báo cáo này và checklist đi kèm là thay đổi tài liệu; không sửa mã nguồn, cấu hình, migration hoặc dữ liệu nghiệp vụ vận hành.

## 1. Kết luận điều hành

NETOPS hiện là **ứng dụng giám sát khả dụng thiết bị/dịch vụ theo phép đo, có lịch sử PostgreSQL, incident, Telegram và trợ lý AI dựa trên bằng chứng**. Mã nguồn hiện tại còn có khám phá IPv4 theo phạm vi cho phép, kiểm kê có nguồn dữ liệu, SNMP chỉ đọc, phân phòng máy và hàng rào định danh thiết bị.

**Bản đang chạy chưa phải toàn bộ phiên bản trong repository.** Image vận hành còn ở migration `0009_discovery`; repository có `0010_lab_monitoring`. Container thiếu Lab Monitoring, Identity Guard và một số thay đổi liên quan. `/api/v2/lab/rooms` thực tế trả `404`. Không thể dùng kết quả test mã nguồn mới để tuyên bố bản đang chạy đã quản lý được ba phòng máy.

**Chưa đủ điều kiện chạy bài kiểm thử đầy đủ ba phòng máy ngay trên stack hiện tại.** Các điểm chặn chính:

1. Chênh lệch image/schema với repository; chưa có phòng máy và Identity Guard trong bản vận hành.
2. Allowlist chỉ có loopback và subnet Docker; chưa có LAN của trường. Không có discovery scope, inventory hoặc SNMP profile/secret được chuẩn bị.
3. Đã tái hiện lỗi sử dụng lịch sử của định danh cũ trong bằng chứng AI và bộ đếm mở incident sau xác nhận IP mới.
4. Đã tái hiện binding MAC cũ chặn thiết bị mới sau tái sử dụng IP, trong khi giao diện/API hiện không có luồng kết thúc binding cũ để giải quyết trường hợp này.

Có đủ bằng chứng để **chuẩn bị pilot có kiểm soát**, bắt đầu bằng một nhóm máy IP ổn định và một switch đã được đối chiếu. Việc cập nhật triển khai, sửa lỗi và thay đổi cấu hình phải là công việc tiếp theo được thực hiện riêng; kiểm toán này không thực hiện các thay đổi đó.

## 2. Phương pháp và mức bằng chứng

| Ký hiệu | Loại bằng chứng | Ý nghĩa và giới hạn |
| --- | --- | --- |
| C | Đọc mã nguồn hiện tại | CodeGraph trước khi tra mã; đọc bổ sung phần nguồn/config không được trả đầy đủ. Không dùng README hoặc báo cáo cũ làm bằng chứng chức năng chạy được. |
| T | Kiểm thử tự động | Unit, mock transport, database tạm và các bài tích hợp trong suite. Test pass không tự chứng minh thiết bị vật lý tương thích. |
| L | Thực thi cách ly | Socket/ICMP loopback thật; SNMP simulator UDP; browser thật với SQLite tạm; PostgreSQL tạm. Dữ liệu tổng hợp chỉ ở môi trường thử. |
| R | Môi trường vận hành hiện tại | Docker inspect/stats, GET API, MCP đọc dữ liệu, truy vấn PostgreSQL chỉ đọc, dữ liệu worker đang tạo và một lượt phân tích AI đã được cho phép. |
| H | Hạ tầng thật tại trường | **Chưa thực hiện**: chưa có CIDR, VLAN, switch, cổng, DHCP/DNS và quyền truy cập thực địa được xác minh. |

Phân loại sử dụng đúng năm mức: **Đã triển khai và kiểm chứng**; **Đã triển khai nhưng chưa kiểm chứng thực tế**; **Hoạt động một phần**; **Có lỗi hoặc rủi ro**; **Chưa triển khai**. Mỗi kết luận kiểm chứng phải đọc kèm ký hiệu môi trường.

Các truy vấn kiểm kê database dùng transaction `READ ONLY`. GET API và lượt chat có thể cập nhật rate counter/audit theo hoạt động bình thường. Không tạo target, inventory, phòng, sự cố giả hoặc notification thử trong database `netops`; không gửi Telegram thử. Worker vận hành sẵn có tiếp tục công việc của nó.

Không chạy discovery trên LAN/Internet; thử mạng mới chỉ ở loopback hoặc namespace container `network none`. Không thực hiện thay đổi Topology, Root Cause Analysis hay tính năng mới.

## 3. Phiên bản và môi trường thực sự đang chạy

### 3.1. Đối chiếu image, mã nguồn và schema

| Hạng mục | Kết quả đo/đọc trực tiếp |
| --- | --- |
| Docker Engine | `29.5.3`, Docker Desktop, Linux/WSL2 `6.6.114.1-microsoft-standard-WSL2` |
| Tài nguyên Docker VM | 2 CPU; `8,165,928,960` byte RAM, khoảng 7.605 GiB |
| Image ứng dụng | `netops-product:latest`, image ID `sha256:242855b7ec89c1391b065973fe515ee33e5df5d1f9bbe8b45d10e939c5c2984c` |
| Python trong image | `3.13.18`; máy chạy suite cục bộ: Python `3.12.10`, Node `v24.15.0` |
| PostgreSQL | `17.12`, image `postgres:17-alpine` |
| Dependency trong image | FastAPI `0.128.2`, Uvicorn `0.48.0`, MCP `2.3.0`, SQLAlchemy `2.0.44`, Alembic `1.17.2`, psycopg `3.2.12`, pysnmp `7.1.26`, cryptography `50.0.2` |
| Alembic trong container và database | `0009_discovery`; `heads` của chính image cũng chỉ tới `0009_discovery` |
| Alembic repository | `0010_lab_monitoring` |
| SHA-256 đối chiếu | 132 file tracked thuộc `services`, `shared`, `infra`, `alembic.ini`, `requirements.txt`: 103 trùng, 14 khác, 15 thiếu. Trong 15 file thiếu có 7 file test đóng gói không cần cho runtime và **8 file sản phẩm/migration mới**. |
| Thiếu ở runtime | `identity_guard.py`, `lab_api.py`, `lab_service.py`, `0010_lab_monitoring.py`, `lab.js`, `lab-dialogs.js`, `lab-view.mjs`, `lab.css` |
| Các file runtime khác repository | `main.py`, `models.py`, `worker.py`, `repository.py`, `product_api.py`, `snmp_api.py`, `snmp_service.py`, `discovery_service.py`, `discovery_worker.py`, và 5 file frontend liên quan |

Không suy ra commit của image chỉ từ tag `latest`. Hash đối chiếu chứng minh image khác repository; chưa xác định chính xác commit dùng để build image.

### 3.2. Dịch vụ Docker và đường đi dữ liệu

```text
Trình duyệt -> monitor-api:8010 -> PostgreSQL
                         |        ^
                         |        | check / SNMP / discovery / incident
                         |     monitor-worker
                         |        |
                         |     monitor-notify -> Telegram
                         |
                         +-> agent -> llm -> Zoho QuickML / Gemini
                               |
                               +-> tools (ping, DNS, TCP, log)
                               +-> monitor-mcp (bằng chứng đã lưu)

ChatGPT -> tunnel -> chatgpt-mcp -> PostgreSQL (read-only mặc định)
                             +-> API đề xuất -> admin duyệt tại portal
```

| Service | Vai trò | Quan sát vận hành |
| --- | --- | --- |
| `monitor-db` | Dữ liệu bền vững trong volume `netops-product_monitor_pgdata` | Up, healthy |
| `monitor-api` | API, xác thực, giao diện, quản trị | Up, healthy; publish `127.0.0.1:8010` |
| `monitor-worker` | Lập lịch availability, SNMP và discovery | Up; không có healthcheck riêng; chứng minh availability đang chạy bằng timestamp/số mẫu mới trong DB |
| `monitor-notify` | Gửi lại notification theo lịch | Up; không có healthcheck riêng; không tạo cảnh báo mới để thử lần này |
| `llm` | Gateway provider thật | Up, healthy; mode `zoho`, deployment `glm-flash-47` |
| `agent` | Orchestrate AI, giới hạn công cụ, kiểm tra bằng chứng | Up, healthy |
| `tools` | MCP công cụ mạng và đọc log | Up, healthy; không publish port ra host |
| `monitor-mcp` | MCP đọc giám sát được cấp phép | Up; auth và `get_metrics` kiểm thử thành công |
| `chatgpt-mcp` | MCP quản trị đọc dữ liệu và tạo đề xuất | Up, healthy; `default_transaction_read_only=on` đo trực tiếp |
| `chatgpt-tunnel` | Đường kết nối MCP bên ngoài | Up; admin UI bind `127.0.0.1:8012`; chưa kiểm thử toàn tuyến từ client ChatGPT bên ngoài |

Cả 10 container có `RestartCount=0` lúc kiểm tra. Các container ứng dụng chạy `appuser`. Compose chưa đặt hạn mức CPU/RAM cho từng container; logging driver là `json-file`, không có tùy chọn rotation trong inspect. Overlay HTTPS tồn tại trong mã nhưng **không có service TLS edge đang chạy**.

### 3.3. Dữ liệu vận hành quan sát được

Ảnh chụp database lúc **08:12:25 UTC+7**:

| Dữ liệu | Số lượng/đặc điểm |
| --- | --- |
| Devices | 7; toàn bộ là website HTTPS `public_web`, enabled và authorized |
| Checks | 3,952; 3,911 đạt, 41 không đạt: 36 `TIMEOUT`, 3 `NETWORK_ERROR`, 2 `DNS_RESOLUTION_FAILED` |
| Khoảng lịch sử check | 20:13:59 ngày 03/12 đến 08:11:39 ngày 05/12/2026, UTC+7 |
| Metrics | 5,016 |
| Incidents | 1 availability incident, đã phục hồi |
| Notifications | 2: `opened` và `recovered`, cùng `sent`, mỗi thông báo 1 attempt |
| Diagnostic results / audit logs | 2 / 200 |
| Users / sessions / proposals | 1 / 1 / 1 |
| Discovery scopes / jobs / assets / observations | 0 / 0 / 0 / 0 |
| SNMP profiles / snapshots / signals | 0 / 0 / 0 |
| Bảng lab và cột identity mới | Chưa tồn tại trong DB vận hành |
| Secret SNMP mount | 0 file JSON |

Lúc **08:13:38**, mỗi website có **10 check trong 10 phút gần nhất**; tuổi check mới nhất khoảng **4.5–59.2 giây**. Đây là bằng chứng scheduler thực sự hoạt động với cấu hình 60 giây hiện tại. Các con số tổng tăng trong quá trình kiểm toán do worker, không phải fixture kiểm toán.

Hai notification lịch sử ghi nhận gửi thành công lúc **21:42:59** và **21:45:40 ngày 04/12/2026**. Theo mã gửi, trạng thái này chỉ được ghi khi Telegram trả HTTP thành công và `ok=true`. Đây là **bằng chứng gửi lịch sử trong hệ thống**, không chứng minh người nhận đã đọc và không thay thế một bài thử nhận cảnh báo mới tại trường.

## 4. Ma trận chức năng

Các mã E bên dưới dẫn tới danh mục bằng chứng mã nguồn ở mục 10; T dẫn tới kết quả kiểm thử ở mục 6.

| Chức năng | Khả năng thực tế | Điều kiện hoạt động | Bằng chứng mã nguồn | Kết quả kiểm thử | Giới hạn |
| --- | --- | --- | --- | --- | --- |
| Stack/API/database | **Có lỗi hoặc rủi ro**: stack hoạt động nhưng khác source hiện tại | Image đồng nhất, migration đúng phiên bản | E01, E02 | R: 10 container; F01; T04 trên PG tạm qua | Healthy không bảo đảm đã triển khai module mới |
| ICMP | **Đã triển khai và kiểm chứng (C,T,L)**: Echo Reply, RTT, thống kê mẫu | IP được phép; route/firewall; quyền chạy ping | E03, E04 | T01, T05; loopback thật đạt | Scheduler gửi 1 gói/lượt; không phản hồi không chứng minh tắt máy/mất Internet |
| HTTP | **Đã triển khai và kiểm chứng (C,T,L)**: HEAD, GET dự phòng khi 405/501, đọc status | Đích authorized; scope hợp lệ | E03 | T01, T05; server HTTP thật | 200–399 được coi đạt; không theo redirect, không kiểm tra nội dung/toàn trang |
| HTTPS | **Đã triển khai và kiểm chứng (C,T,L,R)** | DNS, TCP, TLS tin cậy; outbound hợp lệ | E03 | T05; R: 7 target có check mới | Không kiểm tra đăng nhập hoặc chức năng nghiệp vụ của website |
| TCP | **Đã triển khai và kiểm chứng (C,T,L)**: mở kết nối tới port cụ thể | Khai báo port, route và allowlist | E03, E04 | T01, T05; worker–DB–API loopback | Port mở không xác nhận SQL, SSH login hoặc dịch vụ vận hành đúng |
| DNS | **Đã triển khai và kiểm chứng (C,T,L)**: OS resolution hoặc UDP query trực tiếp | Không port: resolver tại nguồn đo; có port: DNS server và tên query trong path | E03, E04 | T05: DNS UDP loopback thật | Query trực tiếp A/UDP; không DNSSEC, TCP fallback hoặc kiểm định DNS toàn hệ thống |
| TLS | **Đã triển khai và kiểm chứng (C,T,L)**: xác minh cert, hostname, thời hạn và lưu expiry | Đúng tên/SAN; chain được tin cậy; TCP port | E03 | T05: handshake đạt và cert không tin cậy bị từ chối | Chưa có ngưỡng cảnh báo sắp hết hạn; không kiểm định đầy đủ cấu hình TLS |
| Quản lý mục tiêu | **Đã triển khai và kiểm chứng (C,T,R đọc)**: CRUD, phân hệ, loại, protocol, permission riêng | Admin sửa; target được xác nhận quyền giám sát | E05, E06 | T01, T02; API/browser GET-only | Một `Device` có một host và một probe chính; phân loại nghiệp vụ chủ yếu do admin |
| Monitoring nhiều mục tiêu | **Đã triển khai và kiểm chứng (C,T,L,R nhỏ)** | Worker, PG; concurrency và chu kỳ phù hợp | E07 | T01; R: 7 target, concurrency 8 | Chưa benchmark toàn bộ máy ba phòng; không có collector đặt ở từng VLAN |
| Lịch sử/diagnostics/CSV | **Đã triển khai và kiểm chứng (C,T,L,R đọc)** | Viewer đọc; Operator/Admin chạy phép đo | E05, E08 | T01/T02; history runtime đọc được | Diagnostics lưu riêng, không phải check định kỳ mở incident; F03, F06 |
| SNMP kết nối | **Đã triển khai và kiểm chứng (C,T,L); chưa H** | Router/switch authorized, secret mount, UDP 161 hoặc port riêng | E09, E10 | UDP simulator v2c và v3 authPriv qua T01 | R chưa có profile/secret; v3 cố định SHA256/AES128; không SNMP SET/trap |
| Trạng thái/traffic interface | **Đã triển khai và kiểm chứng (C,T,L); chưa H** | IF-MIB/IF-X-MIB, hai snapshot hợp lệ để tính rate | E09, E10 | Simulator có counter, port đổi trạng thái và worker–DB–API | Rate không phải tốc độ Internet máy trạm; mất baseline/reset thì giá trị null |
| Thông số switch | **Đã triển khai nhưng chưa kiểm chứng thực tế (H)**: system, model, CPU/RAM/nhiệt nếu có MIB chuẩn | Switch cung cấp HOST-RESOURCES/ENTITY/ENTITY-SENSOR phù hợp | E10 | Simulator có model, CPU, memory, nhiệt độ | Không tự suy giá trị khi thiết bị thiếu OID; chưa có bộ OID riêng từng hãng |
| Cảnh báo SNMP/port | **Đã triển khai và kiểm chứng (C,T,L)** | Profile hoạt động; chọn `watched_interfaces` đúng | E09 | T01 kiểm thử tín hiệu 3 lỗi/2 lần đạt | Admin-down/unknown không tự coi hỏng; không có cảnh báo threshold traffic/CPU phổ quát |
| Network Discovery | **Hoạt động một phần**: quét IPv4 ICMP/PTR theo scope, thêm nguồn SNMP | CIDR thuộc allowlist, admin bật scope; route từ Docker | E11, E12 | T01 simulator; R scope trống | Không tự chạy chỉ vì laptop cắm LAN; không quét IPv6; không thấy đầy đủ máy chặn ICMP/thiếu bảng |
| IP/MAC/hostname inventory | **Đã triển khai và kiểm chứng (C,T,L); chưa H** | ICMP/PTR; ARP SNMP hoặc import host ARP/DHCP thật | E11–E13 | T01; pipeline simulator UDP/ICMP qua | PTR có thể cũ; ARP/DHCP cache không chứng minh online; MAC không có từ ping |
| Device Mapping | **Hoạt động một phần**: ghép MAC–FDB–bridge port–ifIndex, loại uplink, giữ mơ hồ | SNMP BRIDGE/Q-BRIDGE; IP–MAC có nguồn; đối chiếu uplink | E10, E13 | Simulator: candidate và excluded uplink đúng | Không chứng minh cắm trực tiếp, số bàn/phòng/tầng; chưa H |
| Enrollment inventory | **Đã triển khai và kiểm chứng (C,T,L)** | Admin duyệt từng lô; IP mới, không conflict, không trùng target | E11 | T01; browser phân biệt assignment/enrollment | Phát hiện không tự cấp quyền; mặc định tạo ICMP `network_device`; F04 |
| Device Identity Guard | **Có lỗi hoặc rủi ro**: chặn IP đổi/kết quả tới muộn nhưng chưa kín toàn luồng | Asset liên kết monitoring và có bằng chứng định danh đủ mới | E14, E15 | T04 race PG qua; T10 tái hiện F03/F04 | R chưa triển khai; không phát hiện thay phần cứng khi chỉ có IP/ping, thiếu MAC mới |
| Lab Monitoring | **Đã triển khai và kiểm chứng (C,T,L); chưa H/R** | Module/migration 0010, inventory, membership, target authorized | E15, E16 | T03 browser; T04 PostgreSQL | R `/lab/rooms` 404; tối đa 1,000 asset/phòng; assignment không bật monitoring |
| Đề xuất phân phòng | **Hoạt động một phần**: gợi ý từ candidate switch/ifIndex, admin xác nhận digest | Một candidate, evidence ≤15 phút, room không mơ hồ | E15, E16 | T01/T03/T04 | Không tự phân phòng theo IP; room có 1 switch phụ trách; nếu mơ hồ phải gán thủ công |
| Incident Management | **Có lỗi hoặc rủi ro**: 3 lỗi mở, 2 đạt phục hồi, acknowledge riêng | Check lưu thành công; theo dõi đúng identity | E17 | T01 socket TCP thật; R có incident lịch sử | F03 trộn lịch sử identity; severity theo protocol, chưa có RCA |
| Telegram | **Đã triển khai và kiểm chứng (C,T,R lịch sử)** | Bot token, chat hợp lệ, bot có quyền, outbound Internet, notify worker | E17, E18 | T01 mock retry; R 2 notification sent | Chưa gửi thử mới/đối chiếu người nhận; at-least-once có thể trùng khi crash |
| AI Assistant/Gateway | **Đã triển khai và kiểm chứng (C,T,R giới hạn)** | Operator/Admin, provider thật và credential hợp lệ | E19–E21 | T08 chào, đếm, phân tích HTTPS thật qua | AI không xác nhận nguyên nhân gốc; F03; live tool không mở rộng quyền website public sang allowlist MCP |
| AI đọc inventory/SNMP | **Đã triển khai và kiểm chứng (C,T,L)** | Dữ liệu đã lưu; quyền tài khoản; pagination | E19, E22 | T01/T02; R MCP đọc metric | Chưa có query/tool chuyên biệt tổng hợp `LabRoom`/`LabMembership` theo phòng |
| MCP và AI đề xuất thao tác | **Đã triển khai và kiểm chứng (C,T,R đọc)** | Token riêng; admin cookie+CSRF+mật khẩu để duyệt | E23, E24 | T01; T07 liệt kê tool và đọc metric | Không shell/SSH/SQL tùy ý; chưa thử client ChatGPT bên ngoài tới tunnel |
| Authentication/RBAC | **Đã triển khai và kiểm chứng (C,T,L,R giới hạn)** | Token không trùng hoặc account/session hợp lệ | E06, E24 | T01/T03; R 401/403/200 đúng các GET đã thử | F08 trước khi publish LAN; API quản lý user hiện có tạo/list, chưa có luồng đổi mật khẩu/vô hiệu user |
| Lưu trữ/retention | **Có lỗi hoặc rủi ro** | Bảo trì, backup và đo tăng trưởng thực tế | E25, E26 | T01; R số liệu mục 7 | Không có job retention trong compose; chưa dọn lịch sử discovery và nhiều bảng khác; F07 |
| UI/UX | **Đã triển khai và kiểm chứng (T,L,R đọc có giới hạn)** | JS assets cùng phiên bản API, browser hỗ trợ module | E27 | 52 JS tests; browser 320/390/768/1440; xem ảnh | Chưa audit WCAG đầy đủ; F06 và thông báo lỗi lab 409 còn chung chung |
| Physical Network Topology / RCA tự động | **Chưa triển khai** theo nghĩa nghiệp vụ | Cần dữ liệu/kiểm chứng khác ngoài scope kiểm toán | E08, E20 | API topology hiện trả `links=[]`, `physical_discovery_available=false` | View có tên Topology chỉ là inventory nodes; phân tích AI không phải RCA |

## 5. Đánh giá 12 tình huống thực tế

### 5.1. Cắm laptop vào LAN và phát hiện thiết bị

**Có điều kiện, không phải plug-and-play.** Admin phải được cấp đúng CIDR, cấu hình allowlist ở API/worker/tools, tạo scope và bật lịch. Worker gửi ICMP tới IPv4 trong scope, lấy PTR nếu bật; có thể kết hợp ARP từ SNMP router/switch. Scope bật sẽ cho phép quét theo lịch, không chỉ một lần bấm tay.

Giới hạn mã hiện tại: 16 scope không chồng lấn; tối đa 1,024 địa chỉ/scope; ICMP concurrency tối đa 32; deadline 180 giây/job; một discovery job hoạt động toàn hệ thống; queue tối đa 16. Chu kỳ scope tối thiểu 300 giây, mặc định 3,600 giây.

Docker Desktop có mạng ảo riêng; route từ Windows không tự chứng minh route/ACL từ container. Không dùng ARP cache container làm MAC của LAN thật. Chưa thực hiện tình huống này ở trường, và allowlist vận hành hiện chưa chứa LAN trường.

### 5.2. Giám sát nhiều PC, router, switch và máy chủ

Mỗi target có host, protocol, port/path nếu cần, interval, timeout, enabled và authorized. Worker độc lập LLM, lease bằng PostgreSQL row locks, lưu check/metric và cập nhật incident trong cùng luồng. Có thể theo dõi PC bằng ICMP; máy chủ bằng TCP/HTTP(S)/DNS/TLS; switch/router thêm SNMP khi có cấu hình.

Chứng minh hiện có: 7 website được đo đều; test nhiều poll SNMP đồng thời trên simulator và TCP worker cục bộ. **Chưa có số đo tải đủ toàn bộ ba phòng**, chưa có agent/collector từ xa. Một target chỉ có một phép availability chính; không tự coi tên loại “database” là kiểm tra truy vấn SQL.

### 5.3. Xác định IP, MAC, hostname và cổng

IP lấy từ phạm vi ICMP/quan sát nhập hoặc SNMP neighbor; MAC lấy từ `ipNetToMedia`, `ipNetToPhysical` hoặc file ARP/DHCP do quản trị viên nhập. Hostname lấy từ PTR, DHCP import hoặc SNMP system của thiết bị nguồn. Thiếu dữ liệu phải hiển thị chưa rõ; hệ thống không thực hiện xác minh tên Windows/NetBIOS/OS của mọi PC.

Vị trí logic được ghép bằng MAC trong BRIDGE/Q-BRIDGE FDB, ánh xạ bridge-port sang ifIndex; LLDP và uplink do admin khai báo được dùng để loại uplink. Các trạng thái `candidate`, `ambiguous`, `shared_port`, `unknown` được giữ lại; `direct_attachment_verified=false`.

**Candidate không phải bằng chứng vị trí vật lý đã xác minh.** Cần đối chiếu patch panel, cổng thật, switch nhánh, AP, hypervisor, LAG/uplink và sơ đồ bàn máy. Không suy số phòng/tầng từ một dòng MAC table.

### 5.4. Giám sát băng thông, trạng thái cổng và thông số switch

SNMP v2c hoặc v3 authPriv, đọc secret tham chiếu từ server. Thu IF-MIB/IF-X-MIB: admin/oper status, speed, octet/error/discard counter; hai snapshot cùng cấu hình tạo bps/utilization. Counter64 được ưu tiên; counter reset, reboot, discontinuity và wrap không an toàn cho kết quả null thay vì bịa rate.

System/model/CPU/RAM/nhiệt độ chỉ có khi MIB chuẩn tương ứng tồn tại. Chưa chứng minh trên model switch của trường; không có profile và secret trong stack hiện tại. Một lượt thu quá deadline hoặc lỗi bảng có thể thất bại; cần kiểm tra tương thích đầy đủ, không chỉ SNMP system test. Phải chờ ít nhất hai snapshot thành công trước khi đánh giá băng thông.

### 5.5. Quản lý tập trung ba phòng máy

Source có room, vị trí mô tả, số máy dự kiến, switch phụ trách, tập ifIndex phục vụ/uplink, archive, bulk assignment và chuyển phòng có xác nhận. Membership gắn asset kiểm kê vào một phòng; **gán phòng không tự cấp phép hoặc enroll monitoring**. Máy khai báo trực tiếp trong Monitoring cũng chưa tự trở thành asset của phòng.

Dashboard phòng có sáu trạng thái: responsive, no_response, unknown, stale, unmonitored, identity_review. Lấy check đúng `identity_revision` và `target_host`; số máy dự kiến không sinh PC giả. Một room có một switch phụ trách; trường hợp nhiều switch hoặc thiếu mapping phải gán thủ công và diễn giải giới hạn uplink.

Browser/PG tạm đã qua, **runtime chưa có module/bảng phòng**. Chưa thể triển khai buổi demo ba phòng bằng stack hiện tại mà bỏ qua F01.

### 5.6. Phát hiện PC không phản hồi

Sau enroll và cấp quyền ICMP, worker lưu kết quả từng lượt. Không phản hồi có thể do firewall, sleep, route, ICMP filter/rate-limit, dây/cổng hoặc máy dừng; hệ thống không phân biệt chắc nguyên nhân chỉ từ ping. Phòng có dấu dữ liệu cũ khi check quá `max(180 giây, 3 × interval)`.

Sau 3 phép availability không đạt liên tiếp mới mở incident; 2 lần đạt mới phục hồi. Với interval T, thời gian phát hiện phụ thuộc pha lịch, thời lượng phép đo và hàng đợi, không có cam kết cảnh báo tức thời. Không dùng thao tác diagnostic lưu riêng để giả định đã tạo incident định kỳ.

### 5.7. Thiết bị đổi IP hoặc IP bị tái sử dụng

Nếu có asset liên kết và nguồn IP–MAC mới, source mới tăng identity revision, block target cũ, đưa status unknown và loại kết quả in-flight không còn khớp. Admin phải xác nhận binding mới ≤15 phút, không xung đột, đúng scope/revision; không tự retarget hoặc âm thầm chuyển lịch sử sang phần cứng khác.

**F03/F04 là giới hạn nghiêm trọng đã tái hiện.** Sau xác nhận còn trộn history vào AI/incident; binding MAC cũ có thể làm thiết bị mới bị block không giải quyết được qua luồng hiện có. Nếu không có MAC mới, ping vào IP không phát hiện được phần cứng đã thay. Target tạo thủ công không gắn inventory không có đầy đủ bảo vệ theo MAC. Runtime hiện còn thiếu hoàn toàn Identity Guard mới.

### 5.8. Phát hiện sự cố và gửi Telegram

Check -> incident -> notification pending -> worker gửi Telegram. Có dedup theo incident/event/channel, retry tối đa 8 attempt, backoff, xử lý 429 và ghi delivery theo từng chat. Admin quản lý người nhận; Operator có thể retry notification failed. Acknowledge không đồng nghĩa recovered.

Cần bot/chat đúng, quyền gửi và outbound Internet. DB hiện có hai lần gửi lịch sử thành công; test retry dùng MockTransport. Chưa thử người nhận thực tại trường. Delivery là at-least-once: crash sau khi Telegram nhận mà trước commit có thể gây gửi trùng. Không có tự động chẩn đoán nguyên nhân gốc từ notification.

### 5.9. AI hỗ trợ quản trị viên

Có ba đường: câu hỏi inventory thông dụng được trả lời xác định từ DB; planner đề xuất query có schema/allowlist trường và kiểm tra vai trò; phân tích đo sử dụng bằng chứng, Gateway provider thật và grounding chọn mã bằng chứng. Live diagnostic tối đa 2 phép/lượt, chỉ trên alias/host/port được server gắn và phạm vi tool cho phép. Read log cần nguồn đã cấu hình; không phải thu thập syslog tự động từ mọi thiết bị.

Đã thử câu chào qua provider thật; đếm đúng 7 target từ DB; phân tích HTTPS đã lưu qua Zoho thành công sau khi người dùng cho phép gửi dữ liệu đã ẩn danh. Không lấy lượt chào làm bằng chứng AI chẩn đoán mạng. Kết quả hiện chỉ chứng minh một trường hợp phân tích, không phải độ chính xác trên mọi lỗi mạng. **F03 làm giảm tin cậy sau thay định danh.** Chưa có công cụ đọc/tổng hợp phòng máy chuyên biệt.

### 5.10. Giám sát LAN và website Internet đồng thời

Source hỗ trợ `network` theo CIDR allowlist và `public_web` cho HTTP/HTTPS/TLS với DNS chỉ trả địa chỉ Internet hợp lệ. Resolve lại mỗi lượt và pin địa chỉ khi kết nối; DNS chứa private/mixed address bị từ chối. Website public không cần đưa cả Internet vào allowlist LAN.

Runtime chứng minh nửa website; LAN thật chưa thử. MCP live tools vẫn theo allowlist CIDR riêng: quyền `public_web` không tự cho phép AI ping/check-port public host. Bằng chứng web đã lưu và probe web chuyên dụng vẫn dùng được; không mở `0.0.0.0/0` để né lỗi policy.

### 5.11. Switch chưa bật SNMP

Vẫn có thể đo ICMP/TCP/HTTP(S) target và khám phá ICMP/PTR nếu route cho phép. Để có MAC, admin có thể xuất cache từ **adapter vật lý được chọn rõ** bằng `scripts/export-discovery-evidence.ps1`, hoặc lấy lease từ Windows DHCP server với module/quyền tương ứng, rồi import file trong 15 phút.

Không có SNMP hoặc FDB từ nguồn tương đương thì **không có đo traffic/oper status switch và mapping MAC–port tự động**. Có thể gán phòng thủ công sau khi kiểm kê, không cần phát triển agent/Topology để thực hiện pilot cơ bản. ARP cache chỉ chứa láng giềng đã biết; qua router thường không lộ MAC của tất cả PC VLAN khác. File DHCP không chứng minh thiết bị còn đang hoạt động.

### 5.12. Không cài agent trên PC

Giám sát khả dụng ở mức mạng, discovery, inventory có nguồn và phòng máy **không yêu cầu agent PC**. Cần IP/route, firewall cho phép phép đo, nguồn MAC/hostname và quy trình xác nhận phòng. Không có agent đồng nghĩa không có bằng chứng chắc CPU/RAM/disk/process/user/software của PC hoặc trạng thái nguồn. SNMP hiện giới hạn profile ở router/switch, không phải bộ quản trị máy Windows.

## 6. Kết quả kiểm thử chạy lại

| Mã | Bài thử/lệnh | Môi trường và kết quả | Điều không được suy ra |
| --- | --- | --- | --- |
| T01 | `.venv\Scripts\python.exe -m pytest -q` | **415 passed, 109 warnings, 115.14 giây**, exit 0; đặt DB mặc định `sqlite://`, allowlist loopback và `PYTHONDONTWRITEBYTECODE=1`; fixtures tự tạo DB/file tạm | Chưa chạy toàn suite trên Linux/Python 3.13; không phải H |
| T02 | `node --test tests/*.cjs` | **52 passed**, 0 fail/skip; khoảng 0.44 giây | Nhiều bài là DOM/module test, không thay browser thật |
| T03 | `node scripts/verify-lab-browser.cjs` | Edge headless, FastAPI hiện tại + SQLite tạm: login admin/viewer, 6 trạng thái, detail/edit/create, suggestion, confirm identity, assign/unassign/transfer; light/dark 320/390/768/1440px; 0 browser exceptions | Dữ liệu fixture tổng hợp; không chứng minh room vận hành đã tồn tại |
| T04 | `verify-lab-postgres.py`, đổi container đích trong bộ nhớ khi chạy | Hai container dùng một lần, chung namespace `network none`, tách hẳn DB vận hành. Upgrade schema thực 0009 -> 0010 giữ record; in-flight old-IP result bị loại; xác nhận identity; concurrent assignment idempotent; rollback/re-upgrade giữ membership; query phòng qua | Không triển khai migration production. Container thử đã được xóa; không còn `netops-audit-*` |
| T05 | Harness Python chạy từ stdin, server HTTP/TLS/DNS tạm | Thực thi thật cả 6 protocol: HTTP 1.93 ms, TCP 0.92 ms, ICMP 1.0 ms, HTTPS 20.07 ms, TLS 4.33 ms, DNS UDP 0.27 ms. Cert không được tin cậy -> `TLS_CERT_INVALID` | Latency loopback một mẫu không phải benchmark; TLS dùng CA tạm, không sửa trust store máy |
| T06 | GET API vận hành bằng anonymous/viewer/operator/admin | `/health` 200; anonymous `/devices` 401; viewer `/devices`, discovery, inventory, notifications 200; viewer/operator `/users` 403; viewer Telegram settings 403; admin đọc users/settings 200; `/lab/rooms` 404 | Không kiểm thử mutation production bằng dữ liệu giả |
| T07 | MCP `tools/list`, `get_metrics` | `tools`: 4 tool; monitoring MCP: 7 tool; admin MCP: 16 tool. Monitoring không token -> 401; đọc metric device 11 -> 200, không tool error; admin DB read-only on | Chưa gọi probe mới qua MCP lên LAN hoặc thử external tunnel end-to-end |
| T08 | API AI vận hành | Chào: 200/done ok, 2.76 s; đếm: đúng 7 target, 0.06 s, đường DB; diagnose device 11: 200/done ok, 1.39 s, có evidence/tool_result/usage/delta, không error/notice fallback | Một lần phân tích thành công không chứng nhận RCA; chỉ gửi payload ẩn danh đã được người dùng cho phép |
| T09 | `pip check` local và image; secret scanner `--scan-history` | Không broken requirement. Scanner pass, kiểm tra 88 commit/39 ref; không phát hiện key hardcode, private key tracked, frontend key leak hoặc TLS bypass theo rule hiện có | Không phải kiểm toán CVE hiện thời, pentest hoặc bảo đảm không có mọi kiểu secret |
| T10 | Hai harness tái hiện định danh, SQLite in-memory, không network | **Tái hiện F03 và F04** ở mục 8; không chỉnh source/test file | Suite xanh hiện chưa bao phủ các ca này |
| T11 | `check_target_workspaces.cjs` desktop và `--mobile` | Qua ở 1440 và 390px; GET-only proxy tới API thật, assets từ repository; phân hệ, form không submit, scope AI, nhãn thời gian và layout | Đây là frontend repository + API runtime qua proxy kiểm thử, không khẳng định image đã có frontend Lab mới |

Lần chạy browser Lab đầu trong sandbox timeout CDP ở `Runtime.enable`, trước khi thao tác UI. Chạy lại cùng script ngoài sandbox qua; không sửa mã để làm test xanh. Các warning pytest là deprecation ở Starlette/AnyIO, pysmi và cryptography; không có failure. Báo cáo không gọi warning là lỗi chức năng đã xảy ra.

Artifacts của script có sẵn: `backups/lab-browser/report.json`, các PNG cùng thư mục; `backups/lab-postgres-verification.json`; ảnh workspace ở thư mục temp hệ điều hành. Đây là output kiểm thử bị gitignore, không phải dữ liệu production. Các harness stdin có bước tái hiện/kết quả tóm tắt trong báo cáo này.

## 7. CPU, RAM, lưu trữ và giới hạn suy luận

Ba mẫu `docker stats --no-stream` lúc **08:18:03–08:18:07 UTC+7**, sau khi container PostgreSQL thử đã dọn:

| Container | CPU ba mẫu (%) | RAM khoảng (MiB) |
| --- | --- | --- |
| monitor-api | 0.17 / 0.20 / 5.31 | 89.23–89.30 |
| monitor-worker | 0.70 / 1.73 / 0.75 | 65.08 |
| monitor-notify | 0 / 0 / 1.05 | 60.30 |
| monitor-db | 3.93 / 0.44 / 1.95 | 66.23–66.47 |
| monitor-mcp | 0.13 / 0.18 / 0.17 | 79.36 |
| chatgpt-mcp | 0.16 / 0.17 / 0.14 | 80.14 |
| tools | 19.68 / 0.16 / 19.05 | 48.72 |
| agent | 0.16 / 0.14 / 0.21 | 39.46 |
| llm | 0.14 / 19.20 / 0.13 | 39.63 |
| chatgpt-tunnel | 0.10 / 0.18 / 0.08 | 9.578 |
| Tổng cộng | **25.17 / 22.40 / 28.84** | **577.80–577.97 MiB** |

CPU là phần trăm do Docker báo cho từng container, cộng lại; **100% tương ứng khoảng một logical CPU**, không phải mức hoàn thành hoặc phần trăm toàn bộ laptop. Mẫu ngắn có tác vụ healthcheck/đọc API; không suy ra tải p95, mức nhàn rỗi dài hạn hoặc tải của ba phòng.

| Tài nguyên khác | Số liệu đo |
| --- | --- |
| Host Windows lúc 08:17:09 | Windows 11 Home; Ryzen 7 7435HS, 8 core/16 logical CPU; LoadPercentage 21; RAM tổng 16,454,360 KiB, còn 2,371,020 KiB (khoảng 2.26 GiB) |
| Disk host còn trống | C: `58,130,726,912` byte; D: `93,967,347,712` byte |
| Database `netops` lúc 08:12:25 | `12,302,003` byte, khoảng 11.73 MiB, gồm database/index/metadata theo `pg_database_size` |
| Relation check/metric | `1,687,552` / `1,384,448` byte theo `pg_total_relation_size` |
| Toàn PGDATA lúc 08:18 | 85,272 KiB, khoảng 83.27 MiB; khác kích thước một database vì có cluster/WAL/system files |
| Thư mục workspace | `logs`: 1,359 byte; `data`: 4,025 byte; `backups`: 45,807,898 byte tại ảnh chụp, gồm output kiểm thử |
| Docker toàn máy lúc đầu | Images 1.218 GB; 19 local volume tổng 1.394 GB; build cache 607.3 MB. **Không quy toàn bộ số này cho dự án đang chạy.** |

Chưa đo tăng trưởng dài hạn, IOPS, độ trễ scheduler khi mất nhiều máy, tải switch thật hay pin/nhiệt laptop. Không có số liệu để cam kết quy mô tối đa của ba phòng.

Công thức lập kế hoạch: với N target chu kỳ T giây, kỳ vọng khoảng `N × 86400 / T` check/ngày nếu không bỏ slot. Ví dụ minh họa **120 target/60 giây = 172,800 check/ngày**, chưa kể metric/SNMP/discovery. Đây là phép tính nhu cầu, **không phải cấu hình thực địa đã xác nhận hoặc benchmark đã qua**. Cần đo tăng trưởng DB/WAL thực thay vì nhân kích thước database hiện tại một cách tuyến tính.

## 8. Phát hiện, mức độ và hướng khắc phục

P1 ở đây nghĩa là có thể cản trở hoặc làm sai bài kiểm thử tại trường; không đồng nghĩa lỗ hổng bảo mật CVSS. P2 là rủi ro cần kiểm soát khi vận hành. Không áp dụng sửa lỗi trong lần kiểm toán này.

### F01 — P1: Image vận hành chưa có Lab Monitoring và Identity Guard

- **Bằng chứng R:** hash/missing file, Alembic 0009, thiếu bảng/cột, `/api/v2/lab/rooms` 404. Repository có migration 0010 và `install_lab_api`.
- **Nguyên nhân:** artifact triển khai chưa theo repository, không phải chỉ thiếu bản ghi phòng.
- **Vị trí:** `compose.yaml` các service dùng chung `NETOPS_IMAGE`; `services/monitoring/main.py:121`; `migrations/versions/0010_lab_monitoring.py:11`.
- **Ảnh hưởng:** mở buổi thử theo tài liệu mới nhưng endpoint/UI/schema runtime không có; không thể chứng minh guard ở bản cũ.
- **Khắc phục đề xuất:** backup kiểm chứng restore, build artifact từ revision đã chọn, cập nhật đồng bộ các service cùng image, migration 0010 theo quy trình riêng; kiểm tra hash/API/schema và dữ liệu cũ sau triển khai. Không chỉ chạy `alembic upgrade head` bên trong image cũ: head của nó vẫn là 0009.

### F02 — P1, cấu hình chuẩn bị: Chưa có phạm vi LAN và nguồn SNMP thực địa

- **Bằng chứng R:** API/worker/tools đều có `ALLOWED_NETWORKS=127.0.0.1/32,::1/128,172.30.74.0/24`; discovery/SNMP/inventory đều rỗng; secret SNMP mount có 0 JSON.
- **Vị trí:** `compose.yaml`; `discovery_collector.py:14`; `snmp_collector.py:44`; `security.py:96`.
- **Ảnh hưởng:** CIDR trường bị từ chối; bật UI không tự cấp route/credential. Thiếu SNMP làm mất traffic/interface/FDB.
- **Khắc phục đề xuất:** nhận CIDR/VLAN được phép, route/ACL thực từ container, source IP nhìn từ switch, secret read-only đúng v3/v2c; chuẩn bị scope và target thật bằng admin. Giữ subnet Docker không chồng LAN. Nếu chưa được bật SNMP, chấp nhận phạm vi ICMP/PTR/import/gán phòng thủ công.

### F03 — P1, lỗi tái hiện: History cũ lọt vào AI và ngưỡng incident sau đổi identity

- **Vị trí:** `evidence.py:13` chọn 10 check chỉ theo device ID; `evidence.py:53` dùng check đầu làm latest; `incidents.py:38` lấy 3 check cuối không lọc identity/host; `incidents.py:20` tìm incident mở không phân identity. `Metric` cũng chưa lưu identity/protocol snapshot (`models.py:126`); `ai_data.py:90` đã nêu historical protocol không được snapshot.
- **Cách tái hiện L:** tạo asset MAC A tại `127.0.0.1`; lưu 2 ICMP failure; nhận binding cùng MAC tại `.2`; xác nhận identity qua API, revision thành 3, status `unknown`.
- **Kết quả:** `/devices/{id}/evidence` vẫn trả 2 check cũ và assessment “Latest measured check ... failure”. Lưu **1 failure** ở `.2` tạo **1 incident có failure_count=3**. Ba `target_host` lần lượt `.1`, `.1`, `.2`.
- **Ảnh hưởng:** báo lỗi quá sớm, AI diễn giải sai nguồn/thời điểm/định danh; có thể phục hồi incident cũ bằng kết quả của cấu hình mới. Lab grid đã lọc identity nên có thể bất đồng với AI/incident.
- **Khắc phục đề xuất:** giữ lịch sử nhưng tách rõ current identity và lịch sử; lọc revision/host khi đánh giá current và đếm chuỗi; thiết kế vòng đời incident khi thay identity; snapshot protocol/identity cho dữ liệu cần so sánh. Bổ sung regression cho thay IP, protocol và incident đang mở. Không xóa history để che lỗi.

### F04 — P1, lỗi tái hiện: Binding MAC cũ làm khóa thiết bị mới sau tái sử dụng IP

- **Vị trí:** `identity_guard.py:15` xét mọi asset từng giữ host với MAC khác, không xét tuổi/binding đã kết thúc; `lab_api.py:243` từ chối confirm nếu bất kỳ asset khác vẫn ghi IP/MAC đó. `discovery_service.py:131` lại dùng cửa sổ 900 giây cho conflict mới.
- **Cách tái hiện L:** asset MAC A không enroll, quan sát `.9` cách đây 1 giờ; hiện có MAC B mới ở `.9`, binding current và `conflict=false`; enroll B thành công 200.
- **Kết quả:** preflight lập tức `IP_REUSED`, `probe_allowed=false`, `identity_blocked=true`; confirm B trả **409: “IP vẫn có bằng chứng MAC khác; cần giải quyết xung đột trước”**.
- **Nguyên nhân vận hành:** bằng chứng lịch sử được dùng như binding hiện hành vô thời hạn; API/UI chưa có retire/supersede binding để xử lý PC A đã rời mạng. Chỉ chờ hết 15 phút không giải quyết được nhánh kiểm tra này.
- **Khắc phục đề xuất:** quy định lifecycle/binding hiện hành và tuổi bằng chứng nhất quán; có bước quản trị kết thúc binding cũ đã xác minh, bảo toàn lịch sử, không tự chuyển quyền của A sang B; regression cho DHCP reuse khi A không còn xuất hiện. Trong pilot hạn chế dùng IP tái sử dụng, ưu tiên reservation đã đối chiếu; không nhập binding giả để né khóa.

### F05 — P2, đọc mã: Dashboard tổng và câu trả lời đếm có thể giữ trạng thái cũ

- `repository.py:68` lưu `online/offline`; `main.py:138` và `intelligence.py:77` trả/đếm status lưu, không tính tuổi check. `/health` chỉ trả status tĩnh (`main.py:123`).
- Nếu worker dừng hoặc laptop sleep, API/DB vẫn có thể hoạt động và status cũ vẫn được đếm online. Lab service có cơ chế stale riêng; không nên suy từ đó rằng mọi dashboard đã được bảo vệ giống nhau.
- Chưa dừng worker thật để thử. Đề xuất sau này hiển thị/kiểm tra tuổi mẫu và worker heartbeat đồng nhất. Khi thử thực địa, đối chiếu timestamp với T và áp dụng điều kiện dừng nếu dữ liệu không còn tiến triển.

### F06 — P2, đọc mã: Timeout UI ngắn hơn phép đo backend được phép

- `frontend/portal/state.js:100`: request thường timeout 15 giây; `monitoring-workspace.js:157`: chạy diagnostic không override; `schemas.py:17`: target cho timeout tới 20 giây, chưa kể một số bước DNS/ghi dữ liệu.
- Với đích chậm, UI có thể báo hết chờ trong khi backend còn đo hoặc đã lưu kết quả. Chưa tái hiện trên browser với server chậm 20 giây; đây là rủi ro từ hai budget khác nhau, không phải lỗi quan sát ở mẫu website hiện tại.
- Đề xuất đồng bộ budget và trạng thái hủy/hoàn tất. Pilot dùng timeout phù hợp dưới budget UI và kiểm tra history trước khi bấm chạy lại. SNMP có override 70 giây riêng, không gán lỗi này cho form SNMP.

### F07 — P2: Chưa có bảo trì tự động cho tăng trưởng dữ liệu/log

- `retention.py:14` có dry-run/apply nhưng compose không lập lịch. Rules chỉ gồm check/metric/SNMP snapshot/diagnostic/audit/session/rate counter; chưa prune `discovery_observations`, jobs, incidents, notifications, proposals. Docker `json-file` không có rotation option trong runtime inspect.
- Hiện chưa có bằng chứng disk đầy; đây là rủi ro tăng trưởng khi tăng N và rút chu kỳ discovery. Đề xuất chính sách retention/rotation, backup/restore và đo tăng trưởng phù hợp trước vận hành dài ngày. Không chạy prune trong kiểm toán.

### F08 — P2, điều kiện triển khai: HTTP/cookie hiện chỉ phù hợp truy cập loopback

- R: API bind localhost, `NETOPS_COOKIE_SECURE=0`, TLS edge không chạy. Hiện chưa thấy public bind cho portal.
- Không kết luận đang lộ mật khẩu qua mạng trường từ cấu hình loopback này. Nếu mở portal cho người dùng LAN qua HTTP, credential/session sẽ thiếu bảo vệ truyền tải.
- `auth.py:119` có HttpOnly/SameSite; `deploy/compose.https.yaml` có phương án HTTPS và secure cookie. Phải chuẩn bị TLS/cert/Origin đúng trước khi publish ngoài laptop; không tự đổi bind thành `0.0.0.0` trong buổi thử.

### Các giới hạn vận hành cần phân biệt với lỗi

- Discovery interval mặc định 1 giờ, nhưng evidence dùng cho enroll/identity/suggestion cần trong 15 phút. Quét lại trước khi xác nhận hoặc chọn chu kỳ đã được cho phép phù hợp; không coi proposal biến mất là mất thiết bị.
- Không có SNMP thì không có FDB/traffic/cổng tự động; không có agent thì không có CPU/RAM/process của PC. Đây là giới hạn nguồn dữ liệu, không phải yêu cầu phát triển thêm trước pilot cơ bản.
- Lab UI dùng thông báo 409 chung ở `state.js:86` cho nhiều lỗi `/lab/...`; nên đọc JSON chi tiết và tải lại evidence khi gặp conflict, không mặc định chỉ là trùng tên.
- Chưa có quản trị user đầy đủ qua UI/API ngoài tạo/list; cần chuẩn bị tài khoản thật và kế hoạch thu hồi quyền phù hợp trước cấp cho nhiều người.

## 9. Trả lời bảy câu hỏi quyết định

1. **NetOps hiện là sản phẩm gì?** Ứng dụng web NetOps giám sát availability và bằng chứng mạng, có inventory/SNMP/Lab MVP trong source, incident/Telegram và AI được giới hạn quyền. Chưa là hệ thống quản trị endpoint, physical topology hoặc RCA tự động hoàn chỉnh.
2. **Đã giải quyết bài toán nào?** Đo và lưu availability theo sáu protocol; theo dõi website Internet thực; quản lý target/phân quyền; incident theo chuỗi đo và gửi Telegram lịch sử; đọc/giải thích dữ liệu qua AI/MCP. Source đã chứng minh thêm SNMP/discovery/mapping logic/phòng máy trong môi trường cách ly.
3. **Dùng tại trường tới đâu?** Phù hợp pilot agentless theo dõi phản hồi mạng và website, kiểm kê có nguồn, gán phòng và SNMP nếu hạ tầng hỗ trợ. Chưa chứng minh đủ mọi PC/switch/VLAN và tải ba phòng; chưa thể dùng bản runtime hiện tại cho Lab Monitoring.
4. **Chuẩn bị gì trước ba phòng?** Đồng nhất image/schema, xử lý/kiểm chứng F03/F04, backup/restore, danh sách CIDR/VLAN/IP/MAC/port thật, quyền quét, route/ACL từ Docker, DHCP/DNS, firewall PC, secret SNMP và MIB tương thích, ba room/membership/enrollment thật, account/Telegram recipient, lịch đo tài nguyên và tiêu chí dừng. Xem [checklist thực địa](FIELD_TEST_CHECKLIST.md).
5. **Lỗi nào cản trở buổi thử?** Ưu tiên F01–F04; F05–F08 ảnh hưởng độ tin cậy hiển thị, thao tác và thời gian vận hành. Không coi full test pass là đã giải quyết các lỗi tái hiện bổ sung.
6. **Chức năng nào chưa cần phát triển thêm?** Không cần viết lại probe engine, CRUD target, RBAC, SNMP collector chuẩn, discovery scope/import, room assignment, incident/Telegram hoặc Gateway/MCP để bắt đầu pilot giới hạn. Cần triển khai đúng và khắc phục lỗi đã tìm. Chưa cần thêm Topology, RCA, agent PC, auto OS fingerprinting hoặc automation sửa mạng trong giai đoạn này.
7. **Đủ điều kiện kiểm thử thực địa chưa?** **Chưa cho bài thử đầy đủ ba phòng trên stack hôm nay.** Cho phép chuyển sang pilot sau khi các điểm chặn được xác minh; sau pilot nhỏ mới mở rộng theo checklist. Nếu chưa có SNMP, chỉ nhận phạm vi nghiệm thu ICMP/PTR/import/gán phòng thủ công, không nhận nghiệm thu mapping/traffic.

## 10. Danh mục bằng chứng mã nguồn

Line number tham chiếu source repository tại commit kiểm toán; các file runtime khác source đã được nêu riêng ở mục 3.

| Mã | Nguồn chính |
| --- | --- |
| E01 | [compose.yaml](../compose.yaml), [Dockerfile](../infra/Dockerfile), [HTTPS overlay](../deploy/compose.https.yaml) |
| E02 | [db.py](../services/monitoring/db.py):18; [migration env](../services/monitoring/migrations/env.py):7; [0010](../services/monitoring/migrations/versions/0010_lab_monitoring.py):11; migrations 0001–0009 |
| E03 | [probe.py](../services/monitoring/probe.py):37,83,106; HTTP status/deadline, DNS UDP và các nhánh sáu protocol |
| E04 | [tools.py](../services/mcp_tools/tools.py):52,121,173,200,260; [security.py](../services/mcp_tools/security.py):49,70,96; [config.py](../services/mcp_tools/config.py):76 |
| E05 | [schemas.py](../services/monitoring/schemas.py):6; [main.py](../services/monitoring/main.py):138,163,203,222; [repository.py](../services/monitoring/repository.py):8,28 |
| E06 | [auth.py](../services/monitoring/auth.py):23,63,81,97; [main.py](../services/monitoring/main.py):69; [target_classification.py](../shared/target_classification.py):4 |
| E07 | [worker.py](../services/monitoring/worker.py):27,45,81; [repository.py](../services/monitoring/repository.py):20 |
| E08 | [product_api.py](../services/monitoring/product_api.py):34,83,100; [monitoring-workspace.js](../services/frontend/portal/monitoring-workspace.js):17,141,173 |
| E09 | [snmp_service.py](../services/monitoring/snmp_service.py):19,36,67,88,107; [snmp_api.py](../services/monitoring/snmp_api.py):13,35,55,71 |
| E10 | [snmp_collector.py](../services/monitoring/snmp_collector.py):10,26,44,114,222 |
| E11 | [discovery_api.py](../services/monitoring/discovery_api.py):19,59,110,180,197 |
| E12 | [discovery_collector.py](../services/monitoring/discovery_collector.py):14,25,34; [discovery_worker.py](../services/monitoring/discovery_worker.py):13,24,54 |
| E13 | [discovery_service.py](../services/monitoring/discovery_service.py):18,28,59,160,178; [export-discovery-evidence.ps1](../scripts/export-discovery-evidence.ps1) |
| E14 | [identity_guard.py](../services/monitoring/identity_guard.py):6,23,34,42; [repository.py](../services/monitoring/repository.py):28 |
| E15 | [lab_api.py](../services/monitoring/lab_api.py):16,109,140,175,205,222 |
| E16 | [lab_service.py](../services/monitoring/lab_service.py):12,16,29,74,100; [lab-view.mjs](../services/frontend/portal/lab-view.mjs):3; [lab.js](../services/frontend/portal/lab.js):14 |
| E17 | [incidents.py](../services/monitoring/incidents.py):7,11,17; [models.py](../services/monitoring/models.py):136,151,194 |
| E18 | [notify.py](../services/monitoring/notify.py):75,109,171; [operations.py](../services/monitoring/operations.py):25,33 |
| E19 | [intelligence.py](../services/monitoring/intelligence.py):57,121; [ai_reader.py](../services/monitoring/ai_reader.py):162,184,205,247; [ai_data.py](../services/monitoring/ai_data.py):79,99; [data_access.py](../shared/data_access.py):25 |
| E20 | [product.py](../services/agent/product.py):37,84,104,198; [grounding.py](../services/agent/grounding.py):61,191,229; [evidence.py](../services/monitoring/evidence.py):9,53 |
| E21 | [gateway main](../services/llm_gateway/main.py):102,116,172,185,246; [zoho.py](../services/llm_gateway/zoho.py):8,24,37; [zoho_oauth.py](../services/llm_gateway/zoho_oauth.py):18; [data_planner.py](../services/llm_gateway/data_planner.py):23 |
| E22 | [discovery_ai.py](../services/monitoring/discovery_ai.py):10,23; [snmp_ai.py](../services/monitoring/snmp_ai.py):8 |
| E23 | [mcp_server.py](../services/monitoring/mcp_server.py):17; [mcp_app.py](../services/monitoring/mcp_app.py):12; [admin_mcp.py](../services/monitoring/admin_mcp.py):82; [admin_mcp_app.py](../services/monitoring/admin_mcp_app.py):10; [MCP tools server](../services/mcp_tools/server.py):54 |
| E24 | [agent_contracts.py](../services/monitoring/agent_contracts.py):21; [agent_approvals.py](../services/monitoring/agent_approvals.py):75,130,155; [agent_tools.py](../services/monitoring/agent_tools.py):13 |
| E25 | [models.py](../services/monitoring/models.py); [retention.py](../services/monitoring/retention.py):14 |
| E26 | [product_ops.py](../scripts/product_ops.py):18,32,48; [scan_secrets.py](../infra/security_check/scan_secrets.py):157 |
| E27 | [state.js](../services/frontend/portal/state.js):69,93; [app.js](../services/frontend/portal/app.js):264,298,520; [discovery.js](../services/frontend/portal/discovery.js):14; [snmp.js](../services/frontend/portal/snmp.js):12; [core.mjs](../services/frontend/portal/core.mjs); các view/dialog/style cùng portal |

Các test chính đã đọc và chạy: `test_monitoring_v2`, `test_monitoring_schedule`, `test_probe_deadline`, `test_http_get_monitoring`, `test_public_website_monitoring`, `test_snmp*`, `test_discovery*`, `test_lab*`, `test_unified_auth`, `test_agent_approvals`, `test_ai_data*`, `test_ai_evidence_guard`, `test_prompt_injection`, `services/mcp_tools/tests`, cùng các test JavaScript theo `pytest.ini` và `tests/*.cjs`.

## 11. Giới hạn kiểm toán còn lại

- Chưa có H: cáp/patch panel, model/firmware/MIB switch, VLAN/ACL, DHCP reuse thực và toàn bộ ba phòng chưa được xác minh.
- Chưa chạy full suite Linux/Python 3.13, soak test nhiều ngày, benchmark toàn quy mô, backup/restore dữ liệu vận hành hiện tại, audit CVE mới nhất hoặc pentest độc lập.
- Migration giữ bản ghi và rollback được kiểm tra trên PG tạm với dữ liệu tổng hợp, không phải restore snapshot production. Không chạy schema upgrade hay restore trên DB vận hành.
- Telegram có bằng chứng gửi lịch sử và retry test; chưa gửi thử mới hoặc xác nhận nhận trên điện thoại. External ChatGPT tunnel chưa thử toàn tuyến.
- Test GET và browser không chứng minh mọi mutation trên deployment cũ; mutation của tính năng mới được kiểm thử ở môi trường cách ly.
- Không kết luận PC tắt nguồn/mất Internet từ ping; không kết luận vị trí vật lý từ FDB; không gán tỷ lệ hoàn thành tùy ý.
