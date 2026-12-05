# Giám sát phòng máy: chuẩn bị kiểm thử tại trường

MVP phát triển trên commit `2c6568d`. Đặc tả và hợp đồng API:
[LAB_MONITORING_MVP.md](LAB_MONITORING_MVP.md).

## Cập nhật môi trường

Migration mới: `0010_lab_monitoring`, kế tiếp `0009_discovery`. Migration chỉ thêm
bảng phòng/gán máy và các trường phiên bản định danh, không tạo phòng hoặc thiết bị mẫu.
Downgrade giữ các bảng/cột mới để có thể rollback mã nguồn mà không mất dữ liệu.

Trước khi cập nhật môi trường đang vận hành, dùng quy trình backup/restore trong
[DEPLOYMENT.md](DEPLOYMENT.md). Build rồi khởi động lại các dịch vụ Python dùng chung
image hiện tại theo quy trình triển khai của dự án. `monitor-api` chạy `alembic upgrade head`
trước khi khởi động. Dừng worker cũ trong lúc nâng cấp và chỉ cho worker chạy sau khi API
healthy; không chạy đồng thời worker cũ có thể bỏ qua cơ chế khóa định danh.
Không đổi tên/xóa volume PostgreSQL. Không cần thêm dịch vụ Compose, container hoặc agent.

Phiên làm việc này chỉ build image riêng `netops-lab-mvp:local` và kiểm thử cách ly;
chưa thay image/migration của stack production đang chạy. Gói ZIP cũ trong `dist/`
chưa được đóng gói lại; dùng mã nguồn hiện tại khi triển khai.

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
- Lịch sử cũ vẫn truy cập được trong chức năng giám sát hiện có. Bản ghi trước migration chưa có
  phiên bản/host sẽ không được dùng để khẳng định trạng thái phòng; cần phép đo mới.
- Bảo vệ này phản ứng với bằng chứng đã thu được. ICMP không xác thực phần cứng và không tự
  phát hiện việc tái sử dụng IP trước khi Discovery có bằng chứng mới. Cổng chung/uplink, MAC trùng
  ở nhiều phạm vi và dữ liệu cache cần người quản trị đối chiếu thực tế.

## Kịch bản nghiệm thu tại trường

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
