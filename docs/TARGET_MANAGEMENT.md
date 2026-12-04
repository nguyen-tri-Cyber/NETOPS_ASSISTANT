# Phân hệ quản lý mục tiêu giám sát

## Mục tiêu và hợp đồng

Tách nghiệp vụ quản trị thành Hạ tầng mạng (`infrastructure`) và Dịch vụ & Website
(`services`), dùng chung bảng `devices`, ID, lịch sử, worker, PostgreSQL và MCP hiện có.
Không tạo stack, dữ liệu mẫu hoặc quyền kết nối mới.

| Phân hệ | `target_kind` |
| --- | --- |
| infrastructure | router, switch, firewall, server, vm, network_device |
| services | website, api, database, dns, ssh, tls, other_service |

`target_category` và `target_kind` là phân loại nghiệp vụ. `service_type` tiếp tục là
phép đo (icmp/dns/tcp/http/https/tls). `target_scope` chỉ là ranh giới kết nối
network/public_web. Router có thể được kiểm tra bằng HTTPS; API nội bộ vẫn thuộc
Dịch vụ & Website. Loại Database/SSH dùng gợi ý TCP, chỉ chứng minh kết nối cổng,
không chứng minh truy vấn database hoặc đăng nhập SSH thành công.

API thêm hai trường tùy chọn, trả hai trường trong dữ liệu đọc. Loại phải thuộc
phân hệ tương ứng. PUT từ client cũ bỏ cả hai trường sẽ giữ phân loại đã lưu.
Tạo từ client cũ suy ra HTTP(S) → services/website, DNS → services/dns,
TLS → services/tls, ICMP → infrastructure/network_device, TCP → services/other_service.
Không dùng tên, địa chỉ hoặc target_scope để đoán Router/Database/SSH.
Migration chỉ thêm cột và backfill, giữ ID, quyền, lịch đo, trạng thái và lịch sử.

## Phạm vi triển khai

1. target-model: phân loại, migration, validation và CRUD tương thích cũ.
2. target-workspaces (phụ thuộc target-model): hai màn hình quản trị, tổng quan,
   tìm kiếm, lọc loại/phép đo/trạng thái, biểu mẫu theo loại, chi tiết và CSV.
3. target-evidence (phụ thuộc target-model): lọc sự cố/thông báo, nội dung cảnh báo,
   MCP, truy vấn dữ liệu và ngữ cảnh AI có phân loại, phân biệt phép đo với loại.

Trạng thái lưu vẫn online/offline/unknown. UI diễn giải đạt/không đạt theo phép đo;
không kết luận toàn bộ thiết bị hỏng chỉ vì một dịch vụ thất bại. Tạm dừng và chưa
cấp phép vẫn tách riêng. Ngưỡng mở/phục hồi sự cố và phân quyền giữ như hiện tại.

## Kiểm chứng

Python: `.venv/Scripts/python.exe -m pytest -q`.
Frontend: `node --test tests/*.cjs`.
Build: `docker compose build monitor-api`.
Runtime: backup trước migration; đối chiếu số lượng/ID/cấu hình cũ, kiểm tra API,
UI desktop/mobile, phép đo thật trên mục tiêu đã cấp phép, dữ liệu MCP và AI.
Dữ liệu tình huống kiểm thử chỉ nằm trong database tạm; không seed vào sản phẩm.

## Quyết định kiến trúc

Ngày 03/12/2026: mở rộng mô hình hiện có thay vì tạo hai bảng mục tiêu hoặc hai
worker. Điều này giữ nguyên khóa ngoại của lịch sử, sự cố, metrics và thông báo;
API `/api/v2/devices` tiếp tục phục vụ client cũ. Hai trang quản trị dùng chung
biểu mẫu và bảng, có phạm vi nghiệp vụ riêng. Không dùng `target_scope` để phân
nhóm vì API nội bộ và giao diện quản trị HTTPS của Router là các trường hợp hợp lệ.
Hai trường mới có index; không bổ sung thư viện hoặc container.

`GET /api/v2/devices`, `/incidents`, `/notifications` nhận `target_category` và
`target_kind`. `/topology` và `/telemetry` nhận `target_category`.
`POST /api/v2/chat` nhận `target_category` làm phạm vi hội thoại; đổi phân hệ bỏ
ngữ cảnh thiết bị/sự cố cũ, ngăn lịch sử từ phạm vi khác vào lượt hỏi mới.
Truy vấn AI nhận hai bộ lọc mới và nhóm inventory theo category/kind. Câu đếm
Máy chủ lọc kind=server; không đếm Router hoặc Website thành Máy chủ.

## Đối chiếu Case Study Chương 7

Nguồn: [phần A của tài liệu Chương 7](CHUONG_7_LAP_TRINH_MANG.md).

| Yêu cầu Case Study | Tác động và minh chứng của thay đổi |
| --- | --- |
| Client → backend → LLM; backend → MCP | Giữ cấu trúc và xác thực hiện có. Phân hệ hạ tầng phục vụ mạng nội bộ; dịch vụ công khai là phạm vi quản trị bổ sung. |
| Ping, DNS, kiểm tra cổng, đọc log; allowlist mạng | Giữ MCP Tools và kiểm tra quyền hiện có; phân loại nghiệp vụ không mở rộng dải kết nối hoặc cho AI chạy lệnh tùy ý. |
| Không thay đổi cấu hình thiếu xác nhận con người | AI vẫn chỉ đọc/chẩn đoán. CRUD do Admin thao tác qua form; Operator/Viewer giữ quyền cũ. |
| SSE, backoff, giới hạn token, usage/chi phí, bí mật backend | Giữ gateway/provider hiện có; không đưa khóa vào frontend hoặc gửi toàn bộ DB tới model. Zoho trả hoàn chỉnh trước khi backend phát SSE; chưa phải token streaming trực tiếp từ Zoho. |
| Docker và TLS client–backend | Giữ Docker Compose và cấu hình TLS hiện có. Cổng local đang chạy HTTP loopback; cần bật HTTPS với chứng chỉ hợp lệ để nghiệm thu yêu cầu TLS của Case Study. |
| MCP Inspector, OWASP và >=5 kịch bản prompt injection | Regression bảo mật hiện có vẫn chạy. Chưa bổ sung ảnh MCP Inspector, bảng OWASP đầy đủ hoặc bộ minh chứng tấn công với provider thật trong đợt tái cấu trúc này. |

Đây là tái cấu trúc nghiệp vụ quản trị mục tiêu, không phải tuyên bố hoàn tất toàn
bộ hồ sơ nộp Case Study. Chưa có collector SNMP/CPU/RAM, truy vấn SQL hoặc đăng
nhập SSH để khẳng định sức khỏe bên trong thiết bị/dịch vụ.

## Kết quả kiểm chứng vận hành

- Bản cuối đạt 319 kiểm thử Python và 28 kiểm thử JavaScript; quét bí mật/TLS
  bypass đạt. Có một cảnh báo deprecation sẵn có từ Starlette/AnyIO.
- Migration `0006_target_classification` đã chạy trên PostgreSQL thật. Backup ở
  `backups/target-classification-20261203/postgresql.dump` (không đưa lên Git).
- Đối chiếu trước khi bật lại worker: giữ nguyên 6 ID và toàn bộ trường cấu hình
  cũ; giữ 879 check_results, 864 metrics, 151 audit_logs và tài khoản hiện có.
  Các số liệu là snapshot trước migration, không phải tổng số cố định của hệ thống.
- Cả 6 mục tiêu cũ là HTTPS, chuyển thành services/website. Không thêm Router,
  Database hoặc dữ liệu giả để lấp phân hệ Hạ tầng mạng đang trống.
- Phép đo HTTPS thật và chẩn đoán HTTPS thủ công trả thành công; kết quả được lưu.
  Chat dữ liệu lọc đúng hai phân hệ; chat Zoho có tham chiếu phân loại đã kiểm tra.
  Câu đếm Máy chủ trả 0 và Dịch vụ trả 6 đúng với inventory tại thời điểm kiểm tra.
  Monitoring MCP trả 6 mục tiêu kèm phân loại và 5 mẫu metric đã lưu khi kiểm tra.
- Browser kiểm tra danh sách thật, cả hai trang, loại mục tiêu, quyền kết nối,
  cổng Database/SSH, giữ cổng tùy chỉnh khi đổi loại và bỏ ngữ cảnh AI cũ.
  Viewport desktop 1440px và mobile 390px được đặt và xác nhận trực tiếp trên Edge.
- Luồng CRUD, quyền, worker/sự cố/mở/phục hồi/thông báo và migration legacy được
  kiểm tra trên DB tạm. Chưa có Router/Switch/Firewall thật đã khai báo để kiểm
  chứng phản hồi của thiết bị vật lý; không thay thế bằng số liệu giả.

Chạy lại kiểm tra browser chỉ đọc với stack local đang bật:
`node scripts/check_target_workspaces.cjs` và thêm `--mobile` để kiểm tra 390px.
Script dùng token local ở phía proxy kiểm thử, không nhúng token vào trang và không
tạo/sửa/xóa mục tiêu. Ảnh chụp lưu trong thư mục tạm của hệ điều hành.

## Biểu đồ độ trễ ở Tổng quan

Khung độ trễ có bộ chọn Hạ tầng mạng / Dịch vụ & Website riêng. Danh sách mục tiêu
chỉ gồm phân hệ đã chọn; nhóm trống hiển thị thông báo và khóa bộ chọn mục tiêu.
Lần đầu mở, tự chọn nhóm có dữ liệu. Lựa chọn được giữ khi tự đồng bộ trong phiên.
Đổi nhóm sẽ xóa dữ liệu biểu đồ cũ và bỏ qua phản hồi tải chậm từ nhóm trước.

Tiêu đề theo giao thức thực tế: RTT ping, phản hồi HTTP/HTTPS, kết nối TCP,
truy vấn DNS hoặc bắt tay TLS. Phân loại nghiệp vụ không thay đổi ý nghĩa phép đo:
router dùng HTTPS vẫn được ghi là thời gian phản hồi HTTPS. Biểu đồ chỉ vẽ các
phép đo của một mục tiêu, không lấy trung bình chung giữa hạ tầng và dịch vụ.

Kiểm thử: `node --test tests/test_overview_latency.cjs`; script browser bên trên
kiểm tra thêm bộ lọc này với inventory thật trên desktop và mobile.
