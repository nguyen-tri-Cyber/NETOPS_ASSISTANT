# Giám sát phòng máy: chuẩn bị kiểm thử tại trường

MVP phát triển trên commit `2c6568d`. Đặc tả và hợp đồng API:
[LAB_MONITORING_MVP.md](LAB_MONITORING_MVP.md).

## Cập nhật môi trường

`0010_lab_monitoring` thêm phòng, gán máy và các trường phiên bản định danh.
`0011_identity_lifecycle` thêm vòng đời liên kết IP–MAC và phân phiên bản cho sự cố khả dụng.

Trước khi cập nhật môi trường đang vận hành, dùng quy trình backup/restore trong
[DEPLOYMENT.md](DEPLOYMENT.md). Build rồi khởi động lại các dịch vụ Python dùng chung
image hiện tại theo quy trình triển khai của dự án. `monitor-api` chạy `alembic upgrade head`
trước khi khởi động. Dừng worker cũ trong lúc nâng cấp và chỉ cho worker chạy sau khi API
healthy; không chạy đồng thời worker cũ có thể bỏ qua cơ chế khóa định danh.
Không đổi tên/xóa volume PostgreSQL. Không cần thêm dịch vụ Compose, container hoặc agent.

Build từ mã nguồn hiện tại để đưa cả migration lẫn giao diện vào cùng image.

## Quy trình sử dụng

1. Khai báo switch thật trong **Hạ tầng mạng**, bật quyền giám sát và kiểm tra/lưu SNMP.
   Secret SNMP tiếp tục nằm ở cơ chế secret reference hiện có. Đọc SNMP không đổi cấu hình mạng.
2. Trong **Khám phá mạng**, khai báo đúng CIDR được nhà trường cho phép và nguồn SNMP.
   Xác minh Docker có route/ACL tới LAN; cache ARP của container không xác nhận LAN vật lý.
3. Trong **Giám sát phòng máy**, tạo phòng, vị trí và số máy dự kiến. Chọn switch phụ trách;
   khai báo ifIndex cổng phục vụ nếu một switch phục vụ nhiều phòng. Khai báo ifIndex uplink
   để hiển thị lưu lượng và loại cổng đó khỏi đề xuất phân phòng.
4. Trong **Kiểm kê thiết bị**, chọn một hoặc nhiều thiết bị rồi **Gán … thiết bị vào phòng**.
   Hoặc mở phòng → **Gán từ kiểm kê** → tìm/chọn tối đa 100 máy → xác nhận phòng.
   Chuyển máy từ phòng khác cần bật xác nhận chuyển. Gán phòng không tự cấp quyền giám sát.
5. Đăng ký các IP được phép bằng **Đăng ký giám sát** trong Kiểm kê thiết bị. Dữ liệu mới,
   không xung đột và quyền admin là bắt buộc. Máy chưa đăng ký vẫn xuất hiện trong lưới.
6. Mở **Đề xuất phân phòng**, xem MAC, switch, ifIndex và thời điểm bằng chứng rồi xác nhận.
   Đề xuất mơ hồ không có nút duyệt; xử lý bằng gán thủ công hoặc sửa phạm vi cổng của phòng.
7. Mở từng ô máy để xem IP quan sát/đã đăng ký, MAC, tên máy, switch/cổng,
   thời điểm đo và bằng chứng khám phá mạng. Đổi bộ lọc hoặc tìm máy theo IP/MAC/tên.
   Bộ lọc áp dụng trên các máy đã tải; bấm **Tải thêm máy** để đọc phần còn lại.
8. Khi không dùng phòng nữa, **Sửa phòng → Lưu trữ phòng**. Các gán máy và lịch sử được giữ.
   Bấm **Hiện phòng đã lưu trữ** để xem hoặc mở lại.

## Ý nghĩa trạng thái

| Trạng thái | Ý nghĩa |
|---|---|
| Có phản hồi | Có phép đo hiện hành thành công tại host và phiên bản định danh hiện tại |
| Không phản hồi | Phép đo ICMP/TCP hết thời gian hoặc không phản hồi; không khẳng định máy tắt/mất Internet |
| Chưa xác định | Chưa có phép đo hợp lệ ở phiên bản hiện tại hoặc phép đo lỗi không đủ xác định phản hồi |
| Dữ liệu cũ | Phép đo đã quá `max(180 giây, 3 × chu kỳ đo)`; nếu chưa có phép đo thì quan sát quá 15 phút |
| Chưa giám sát | Chưa đăng ký, đã tạm dừng hoặc chưa cấp quyền giám sát |
| Cần xác nhận định danh | Phát hiện đổi IP, xung đột MAC/IP hoặc tái sử dụng IP; khóa quy kết phép đo |

Khám phá mạng và phép đo giám sát được hiển thị riêng. Một lease ARP/DHCP/FDB hoặc tên DNS
không chứng minh máy đang phản hồi. Vị trí cổng chỉ là bằng chứng, không phải topology vật lý.
Uplink chỉ có lưu lượng khi đã cấu hình ifIndex và có snapshot SNMP hiện hành với bộ đếm hợp lệ;
thiếu baseline hoặc bộ đếm bị gián đoạn thì hiển thị chưa có dữ liệu, không dựng giá trị 0.

## Xử lý đổi IP và xung đột

- Discovery khóa target đã liên kết khi thấy IP đổi/xung đột. Host không tự đổi, quyền giám sát
  không tự mở lại. Worker, kiểm tra thủ công, chẩn đoán và SNMP tuân theo khóa này.
- Admin đối chiếu đúng máy và bằng chứng MAC/IP mới, rồi chọn **Xác nhận lại định danh**.
  Endpoint yêu cầu phiên bản đúng, IP thuộc mạng hiện được phép, bằng chứng không quá 15 phút,
  không xung đột và binding MAC/IP hiện hành nếu có MAC. Một IP đã có target khác phải xử lý
  target đó trước; hệ thống không tự gộp hoặc xóa thiết bị.
- Sau xác nhận, tăng phiên bản định danh, trạng thái về chưa xác định và chờ phép đo mới.
  Kết quả đang chạy ở phiên bản/cấu hình cũ bị loại trước khi ghi; không sinh metric/sự cố từ kết quả đó.
  Snapshot SNMP trước thời điểm đổi/xác nhận định danh không được coi là hiện hành.
- Bằng chứng chẩn đoán và ngưỡng cảnh báo khả dụng dùng các phép đo cùng host và phiên bản
  hiện hành. Sự cố khả dụng đang mở của phiên cũ chuyển sang **Đã thay đổi định danh**.
  Lịch sử giữ nguyên kết quả đo và phân biệt việc đổi định danh với sự phục hồi qua phép đo.

### Khi DHCP cấp IP cũ cho MAC khác

1. Trong **Kiểm kê thiết bị**, tìm bản ghi MAC cũ theo IP. Đối chiếu với nguồn DHCP hoặc ARP để
   xác nhận thiết bị cũ đã rời IP đó. Nút **Kết thúc liên kết IP–MAC** hiện cho admin khi
   bằng chứng IP–MAC của bản ghi này đã quá 15 phút.
2. Mở nút, kiểm tra IP và MAC, ghi lý do rồi xác nhận. Hệ thống lưu sự kiện vào lịch sử nhận
   diện và nhật ký quản trị, đồng thời khóa mục tiêu cũ nếu đã đăng ký.
3. Cập nhật bằng chứng IP–MAC cho thiết bị mới. Khi bản ghi mới có bằng chứng hiện hành và
   hết xung đột, chọn nó rồi **Đăng ký giám sát**. Thiết bị mới có mục tiêu và lịch sử riêng.

Bằng chứng đến trễ và phản hồi ICMP chỉ theo IP không mở lại liên kết đã kết thúc. Nếu nguồn
MAC mới lại thấy thiết bị cũ, hệ thống ghi nhận quan sát mới và tiếp tục yêu cầu admin đối chiếu
trước khi bỏ khóa. Thao tác này áp dụng cho hồ sơ giám sát trong NetOps.

Migration `0011_identity_lifecycle` giữ các hàng dữ liệu và gắn phiên bản cho sự cố cũ khi
có phép đo mở sự cố đủ bằng chứng. Sự cố khả dụng đang mở mà không gắn được với định danh
hiện hành sẽ được lưu với trạng thái **Đã thay đổi định danh**. Hãy giữ bản sao lưu trước nâng cấp
để khôi phục bản cũ nếu đã có sự cố hoặc binding được kết thúc theo quy trình mới.

Hệ thống dựa vào bằng chứng đã thu được. ICMP chỉ đo phản hồi tại IP. Quản trị viên cần
đối chiếu dữ liệu cache, cổng dùng chung hoặc uplink và MAC xuất hiện ở nhiều phạm vi.

## Kịch bản nghiệm thu tại trường

Xem [checklist nghiệm thu ba phòng máy](FIELD_TEST_CHECKLIST.md) để chuẩn bị cấu hình và ghi kết quả.

| Thao tác có người phụ trách | Kết quả cần đối chiếu |
|---|---|
| Chọn vài máy đã biết MAC, IP và cổng | So sánh kiểm kê/lưới với nhãn máy và switch thật |
| Chặn ICMP trên một máy thử nghiệm được phép | Hiển thị không phản hồi; không kết luận tắt máy/mất Internet |
| Tạm dừng một mục tiêu | Máy vẫn trong phòng và chuyển sang chưa giám sát |
| Đổi IP của một máy trong phạm vi được phép | Khóa định danh sau khi bằng chứng đổi IP được thu thập; yêu cầu admin duyệt lại |
| Tạo xung đột có kiểm soát trong mạng thử nghiệm riêng | Khóa các target liên quan, không quy kết echo từ IP cũ |
| Đối chiếu uplink có traffic thực | So sánh chiều vào/ra với giao diện switch, có ít nhất hai mẫu hợp lệ |
| Dùng tài khoản viewer/operator | Đọc được phòng, không tạo/sửa/gán/xác nhận định danh |

Các thao tác thay đổi IP/firewall trong bảng là công việc nghiệm thu do người quản trị
thực hiện trên máy/mạng thử nghiệm được phép. NETOPS không tự chạy các thao tác đó.

Chưa kiểm chứng trực tiếp LAN/switch/DHCP của trường trong phiên này. Chưa nghiệm thu tải
lớn hoặc hiệu năng dài hạn; mốc 1000 máy/phòng là giới hạn nhập liệu, không phải cam kết tải.
DHCP Connector, topology vật lý, phân phòng tự động hoàn toàn và RCA chưa triển khai.

## Chạy lại kiểm thử

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/*.cjs
docker build -f infra/Dockerfile -t netops-lab-mvp:local .
node scripts/verify-lab-browser.cjs
.venv\Scripts\python.exe scripts/verify-lab-postgres.py
```

Browser script chạy Edge headless trên API thật ở localhost:18014 với SQLite tạm và fixture
tổng hợp ở `tests/lab_browser_app.py`; không mock API nghiệp vụ. PostgreSQL script dùng các
container hiện có, đưa mã nguồn vào thư mục `/tmp` riêng, tạo DB tên UUID và xóa đúng DB
đó khi kết thúc. Không tạo container kiểm thử. Không chạy hai bản browser script đồng thời.
Kết quả và ảnh ở `backups/lab-browser/`, `backups/lab-postgres-verification.json` (Git bỏ qua).
