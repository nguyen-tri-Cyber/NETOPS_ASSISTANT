# Kiểm tra và xử lý vận hành · 02/12/2026

## Trạng thái đã xác minh

| Hạng mục | Kết quả |
|---|---|
| Sản phẩm chính | `netops-product`, HTTP loopback `8010`, image `netops-product:operations` |
| Test độc lập | `netops-product-e2e`, `18130`, cùng image sản phẩm; volume, credential và subnet riêng |
| Stack cũ | `netops_assistant` đã dừng, restart policy `no`; volume nguồn giữ nguyên |
| Python demo | Dừng đúng 10 process trong cây `scripts/run_demo.py --mode real`; không còn listener 3000/8000/8001/8002 |
| Chuyển dữ liệu | Backup cuối sau khi dừng nguồn; restore vào DB trống; khớp 3 devices, 2844 checks, 2 incidents |
| Phiên bản schema | Migration `0004_operations`: bộ đếm chung, cấu hình runtime và trạng thái từng người nhận |
| Restart | `unless-stopped` được lưu trong Compose cho các app và PostgreSQL sản phẩm |
| Secrets | `.env.production.local` gitignored, credential riêng; tài khoản bootstrap lấy từ cấu hình sản phẩm trước đó |
| Telegram | Token đã lộ không được đưa vào sản phẩm/test mới; chưa gửi thông báo thật trong đợt xác minh |

HTTP sản phẩm: `http://127.0.0.1:8010`. Đăng nhập bằng tài khoản trong `.env.production.local`;
không dùng mật khẩu của `.env.product-test.local`. Không đưa nội dung các file môi trường vào báo cáo/Git.

Backup: `logs/backups/legacy-final-20261202.dump`, manifest checksum `.dump.json`.
SHA-256: `c27ddf2338d29d160c6a28b416056ed84abf3d1fecc54aad61644fbafcc7186b`.
DB staging trước cutover được giữ dưới tên `netops_staging_before_cutover`; volume cũ không bị xóa.

## Thay đổi mã nguồn

- Giao diện NOC đang ở working tree được kiểm chứng lại; bổ sung người nhận Telegram và nút gửi lại, tải audit/sự cố/thông báo cũ hơn.
- Giữ response array của API cũ; thêm `before_id` dương, `limit` tối đa 500 cho checks, metrics, incidents, notifications, audit, diagnostics, telemetry. Đọc trang tiếp theo bằng ID cuối trang trước; dừng khi trang rỗng. Đây là cursor theo ID giảm dần, không phải snapshot bất biến giữa các lần gọi.
- Rate limit là cửa sổ cố định 60 giây, lưu trong PostgreSQL, atomic upsert; dùng chung giữa process/replica. Login tối đa 10/IP/phút, yêu cầu 401 tối đa 30/IP/phút; người dùng/token đã xác thực dùng hạn mức cấu hình. Trả `429` và `Retry-After`. Không tin X-Forwarded-For từ client trực tiếp.
- Telegram: tối đa 20 người nhận từ Cài đặt (Admin); `TELEGRAM_CHAT_IDS` hỗ trợ bootstrap, giữ tương thích `TELEGRAM_CHAT_ID`. Snapshot người nhận ở lần thử đầu. Người đã nhận thành công được bỏ qua khi retry; thay cấu hình người nhận áp dụng cho thông báo mới.
- Retry tự động tối đa 8 vòng, chờ 30, 60, 120… giây, trần 1 giờ; tôn trọng `retry_after` 429 đến 24 giờ. Mỗi vòng có thể gửi tới nhiều người chưa nhận. Hết 8 vòng vẫn giữ `failed`, Operator/Admin có thể xếp lại qua `POST /api/v2/notifications/{id}/retry`; có CSRF/RBAC/audit. HTTP 4xx cũng dừng sau giới hạn này.
- Notification vẫn giao ít nhất một lần: crash sau khi Telegram nhận nhưng trước commit có thể gây trùng. Không tuyên bố exactly-once. Không đưa token lên UI; tắt log INFO của httpx/httpcore trong worker vì URL Telegram chứa credential.
- Retention có CLI dry-run; default lịch sử checks/metrics/diagnostics 90 ngày, audit 365 ngày; dọn session hết hạn và counter cũ. Không xóa thiết bị, sự cố hoặc notification. Chưa bật xóa tự động; chưa có partition hoặc archive lạnh. Cần chọn thời hạn theo nhu cầu trước khi chạy `--apply`.
- Sửa timestamp SQLite thiếu múi giờ khiến bộ lọc 1 giờ hiểu UTC thành giờ local. PostgreSQL tiếp tục trả giờ có offset.
- `pytest.ini` tắt cache provider và đặt basetemp trong `logs/`; fixture browser dùng SQLite file riêng cho các connection đồng thời. Bỏ deprecated startup handler; thêm `path_separator = os` cho Alembic.

Atomic upsert dựa theo [PostgreSQL INSERT](https://www.postgresql.org/docs/17/sql-insert.html),
lifespan theo [FastAPI](https://fastapi.tiangolo.com/advanced/events/),
restart policy theo [Docker Compose](https://docs.docker.com/reference/compose-file/services/#restart).

## Build và khởi chạy lại

Build thông thường cần mạng cho base image/apt/pip. `--pull=false` một mình không bảo đảm offline
nếu Docker vẫn thiếu base image. Đường offline dưới đây dùng image NetOps có sẵn, xác minh hash
`requirements.txt` khớp, không pull và không chạy apt/pip. Khi dependency thay đổi phải build online lại.

```powershell
.venv\Scripts\python.exe scripts/product_ops.py build-cached --cached-base netops-product-e2e-monitor-api:latest --image netops-product:operations
docker compose --env-file .env --env-file .env.production.local -p netops-product -f compose.product.yaml up -d --no-build --pull never --wait
.venv\Scripts\python.exe -m pytest -q
```

Test stack: thêm `.env.product-test.local` thay `.env.production.local`, project `netops-product-e2e`
và overlays `compose.lab.yaml`, `compose.product-lab.yaml`. Token Telegram của test để trống.
Không dùng script E2E hoặc mật khẩu test trên DB sản phẩm.

## Backup, restore và retention

```powershell
.venv\Scripts\python.exe scripts/product_ops.py backup --container netops-product-monitor-db-1 --output logs/backups/product-next.dump
# Chỉ nhận database đích trống; xác minh checksum trước restore.
.venv\Scripts\python.exe scripts/product_ops.py restore-empty --container <new-db-container> --input logs/backups/product-next.dump
# Mặc định chỉ đếm; không xóa.
docker exec netops-product-monitor-api-1 python -m services.monitoring.retention
# Chỉ sau khi chọn thời hạn, kiểm tra dry-run và có backup:
docker exec netops-product-monitor-api-1 python -m services.monitoring.retention --history-days 90 --audit-days 365 --apply
```

Chưa có lịch backup ngoài máy/offsite; bản dump local không bảo vệ trước hỏng ổ đĩa.
Không tự restore đè DB đang dùng. Rollback sau khi sản phẩm đã phát sinh dữ liệu mới cần giữ
backup sản phẩm và xử lý chênh lệch; không đơn giản bật DB nguồn cũ rồi bỏ dữ liệu mới.

## HTTPS và log vận hành

`compose.product.https.yaml` là reverse proxy riêng cho sản phẩm, cùng image local; giữ Host,
cookie, Origin/CSRF, status code/Retry-After và SSE. Chỉ tin proxy có IP cố định `172.30.76.2`;
edge bỏ các forwarded headers do client gửi. Subnet edge dành riêng `172.30.76.0/29`.

```powershell
# Cần thư mục server.crt/server.key đáng tin cậy; chỉ dùng cert lab để kiểm thử local.
$env:NETOPS_TLS_CERT_DIR='<authorized-certificate-directory>'
docker compose --env-file .env --env-file .env.production.local -p netops-product -f compose.product.yaml -f compose.product.https.yaml up -d --no-build --pull never --wait
```

HTTPS ở `https://127.0.0.1:3443`, cookie Secure bắt buộc. Khi bật overlay, dùng HTTPS để đăng nhập;
HTTP 8010 chỉ còn hữu ích để kiểm tra health. Proxy hiện vẫn chỉ bind loopback. Đã xác minh staging
18443 với CA lab, login/session, CSRF và chat Gemini/MCP thật hoàn tất qua SSE; proxy staging đã dừng.
Không triển khai Internet/VPN, cấp domain hoặc cài CA vào trust store của người dùng trong đợt này.

Log: dùng thêm `compose.product.logs.yaml`, đặt `NETOPS_LOG_DIR` tới thư mục nhật ký thật được phép
đọc (mount read-only), và `NETOPS_DEVICE_LOG_SOURCES={"<device-id>":"<log-id>"}` trong file môi trường.
MCP đọc `<log-id>.log` với giới hạn/redaction hiện có. Chưa có mapping cụ thể vì chưa có thư mục
log vận hành và quan hệ log–thiết bị được cung cấp; không gắn log mẫu vào thiết bị thật.

## Kiểm chứng

- Python: 196 passed, 4 subtests passed. Còn một DeprecationWarning từ Starlette/AnyIO phụ thuộc; không suppress toàn bộ cảnh báo hoặc đổi dependency ngoài phạm vi.
- Node unit: 18 passed. Browser fixture: 3 E2E passed; 8 trang × 2 theme, responsive 320–1440px, keyboard, axe không có vi phạm trong phạm vi kiểm thử.
- PostgreSQL: 8 process, 80 requests, chính xác 10 chấp nhận/70 rate-limited; 32 thiết bị claim đúng một lần; 32 notifications × 2 người nhận = 64 mock deliveries không trùng. Script `infra/verify_product_operations.py` chỉ dùng DB test mới `netops_ops_verify`.
- Tải ngắn staging: 60 authenticated reads, concurrency 8, tất cả 200; P95 132.12ms, max 171.38ms. Không phải soak/load test production dài hạn.
- E2E thật ở 18130: HTTP/DNS/TCP/ICMP/TLS và cả 5 diagnostics đạt; AI dùng PostgreSQL + Monitoring MCP + MCP V1, usage thật, done ok, không mock fallback.
- Product browser E2E trên PostgreSQL/Gemini/MCP thật: 1 passed, session khôi phục sau reload, không request cổng 3000; không lỗi JavaScript hoặc vi phạm axe trong phạm vi test.
- Snapshot/restore thực và migration từ schema 0002 đến 0004 được xác minh trước cutover. Health/login/3 thiết bị và Agent real/Gateway gemini/MCP real tại 8010 đều đạt.

Artifact local gitignored: `logs/portal-browser/`, `logs/product-e2e.json`, `logs/product-load.json`,
`logs/cutover-data-counts.json`, `logs/backups/`.

## Trạng thái Git

Giao diện và sửa lỗi được lưu trên nhánh `feature/real-monitoring`. Automatic approval review
chặn bước push vì yêu cầu kiểm tra/xử lý chưa được coi là cho phép xuất toàn bộ thay đổi tới
remote GitHub. Chỉ lưu commit cục bộ; chưa push hoặc merge `main`, chờ người dùng cho phép push.

## Phần chưa thể xác nhận là production-ready

1. Không có thiết bị/credential SNMP, LLDP/CDP và interface mapping thật: chưa thêm collector; topology tiếp tục công khai `links: []`; chưa có CPU/RAM/bandwidth/packet-loss dài hạn.
2. Token Telegram cũ phải được chủ bot `/revoke` qua BotFather và đặt token mới trong `.env.production.local`; chọn người nhận tại Cài đặt rồi recreate worker/API. Không tự đăng nhập Telegram hoặc thay token thay người dùng.
3. Chưa cấu hình VPN/firewall/domain/cert production hoặc thực hiện soak test/security review độc lập. Giữ bind loopback.
4. Chưa có log source–device mapping, archive/partition dài hạn, retention tự động, offsite backup/schedule. Các công cụ và guard được chuẩn bị nhưng không bịa dữ liệu hay âm thầm xóa lịch sử.
