# Chạy NETOPS_ASSISTANT V2

## Cổng quản trị thống nhất

Sau khi cập nhật mã, build lại image để có assets và tuyến `/api/v2/session` mới:
`docker compose -f compose.monitoring.yaml up --build -d --wait`.
Cổng quản trị mở tại `http://127.0.0.1:8010`; nhập token tương ứng vai trò.
Không cần migration database mới. Hướng dẫn thao tác tại [Portal User Guide](23_PORTAL_USER_GUIDE.md).

Để dùng cả V1 Lab và V2 trong cùng Compose project/network:

```powershell
docker compose -f compose.yaml -f compose.monitoring.yaml up --build -d --wait
```

Frontend `:3000` proxy V2 tới `http://monitor-api:8010`; monitoring `:8010` proxy V1 Lab
tới `http://frontend:3000`. Hai cổng phục vụ cùng UI quản trị. Khi chỉ chạy stack monitoring,
quản trị và bằng chứng vẫn hoạt động; V1 Lab cần frontend và các dịch vụ V1 tương ứng.
Chương 7 nằm ở `/lab/chapter7`, tài liệu ở `/lab/guide`.

Chạy Python riêng: đặt `MONITOR_BASE_URL` trên frontend (mặc định `http://127.0.0.1:8010`),
và `FRONTEND_BASE_URL` trên monitoring (mặc định `http://127.0.0.1:3000`). Dùng cổng tùy chỉnh
của bạn nếu đã đổi port. Hai biến này chỉ là địa chỉ upstream, không chứa token.

Khi có nhiều Compose project, mỗi project có thể dùng token khác nhau. Token trong
`.env.v2.local` chỉ khớp với stack đã khởi động bằng file đó (ví dụ Lab ở cổng `18010`);
không mặc định khớp với stack ở `8010` hoặc frontend proxy ở `3000`. Nếu backend trả 401,
kiểm tra lại đúng project/cổng/token; nếu trả 404 tại `/api/v2/session`, cập nhật image API.

## Cập nhật lab local Phase 5

Tạo `infra/tls_demo/certs/` bằng `.venv\Scripts\python.exe infra/tls_demo/generate_certs.py --quiet` trước khi chạy Compose; thư mục này bị Git ignore và chứa private key lab. Tạo file `.env.v2.local` (bị Git ignore) với 6 giá trị ngẫu nhiên riêng: `MONITOR_DB_PASSWORD`, `MONITOR_ADMIN_TOKEN`, `MONITOR_OPERATOR_TOKEN`, `MONITOR_VIEWER_TOKEN`, `MONITOR_MCP_TOKEN`, `LAB_DB_PASSWORD`. Không dùng credential thật của tổ chức trong lab. Nếu máy đã có stack dùng subnet 172.30.44/45, đặt `MONITOR_SUBNET=172.30.54.0/24`, `LAB_SUBNET=172.30.55.0/24`, `MONITOR_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,172.30.54.0/24,172.30.55.0/24`, `MONITOR_HOST_PORT=18010` trong file riêng; chọn dải chưa trùng mạng hiện có.

```powershell
docker compose --env-file .env.v2.local -p netops-v2-labtest -f compose.monitoring.yaml -f compose.lab.yaml up --build -d --wait
.venv\Scripts\python.exe labs/v2_lab/verify_e2e.py
```

Script E2E chỉ dùng project `netops-v2-labtest` và device tên `e2e-*`, kiểm tra RBAC/allowlist/rate, HTTP 503, DNS NXDOMAIN, TLS expired, packet loss, stop/start, incident/recovery, persistence và worker khi LLM vắng mặt. Packet loss dùng `tc netem` với quyền root **chỉ** trong container `lab-host` có `NET_ADMIN`; không cấp Docker socket cho AI. Nếu test giữa chừng thất bại, xem fault còn bật và khôi phục trong cùng project lab: `lab-web web ok`, `lab-dns dns ok`, `lab-tls tls ok`; với `lab-host`, chạy `exec -T -u root lab-host python -m labs.v2_lab.control loss ok`. Script dùng `finally` để phục hồi các fault thông thường.

Nếu muốn thử Gemini thật với key hợp lệ trong `.env` riêng, khởi động Gateway cùng project bằng `LLM_MODE=gemini`, `docker compose --env-file .env --env-file .env.v2.local -p netops-v2-labtest -f compose.yaml -f compose.monitoring.yaml -f compose.lab.yaml up -d --wait llm`. Sau đó chạy `verify_evidence.py` để kiểm tra payload lab đã lọc, rồi `verify_gemini.py`; request sẽ gửi **bằng chứng lab đã rút gọn** tới Gemini và script chỉ in metadata SSE. Telegram thật chỉ chạy khi có bot token và chat ID được chủ sở hữu cung cấp; hiện chưa kiểm chứng.

Sau demo, `docker compose --env-file .env.v2.local -p netops-v2-labtest -f compose.monitoring.yaml -f compose.lab.yaml down` dừng project labtest, giữ PostgreSQL named volume. Không dùng `down -v` nếu cần giữ lịch sử.

## Local / máy chủ nội bộ

Yêu cầu Docker Compose và Python/Node nếu muốn chạy test local. Sao chép `.env.example` thành `.env` (file được gitignore), đặt `MONITOR_DB_PASSWORD`, `MONITOR_ADMIN_TOKEN`, `MONITOR_MCP_TOKEN` bằng ba chuỗi ngẫu nhiên khác nhau; thêm `MONITOR_OPERATOR_TOKEN` và `MONITOR_VIEWER_TOKEN` nếu dùng vai trò đó. Không commit `.env`.

```powershell
docker compose -f compose.monitoring.yaml up --build -d --wait
# Mở http://127.0.0.1:8010 và nhập token vào Dashboard.
docker compose -f compose.monitoring.yaml ps
```

`monitor-api` tự chạy `alembic upgrade head`. `monitor-worker` và `monitor-notify` chạy độc lập. Database dùng named volume `monitor_pgdata`; `docker compose down` giữ volume, `down -v` sẽ xóa dữ liệu và không nên dùng khi muốn giữ lịch sử. Không có port host cho PostgreSQL/MCP. Giá trị `MONITOR_ALLOWED_NETWORKS` phải là CIDR do chủ sở hữu cho phép; mặc định Compose có loopback và mạng monitor nội bộ. Mỗi device cần `authorized=true` để được probe. Với Lab Mode, thêm subnet lab trong `MONITOR_ALLOWED_NETWORKS`.

Ví dụ API từ máy local (thay token bằng biến môi trường, không đưa token vào mã nguồn):

```powershell
$headers = @{Authorization = "Bearer $env:MONITOR_ADMIN_TOKEN"}
$device = @{name='self-check';host='monitor-api';service_type='tcp';port=8010;authorized=$true;interval_seconds=30} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8010/api/v2/devices -Headers $headers -ContentType application/json -Body $device
```

Chạy Chương 7 riêng bằng `python scripts/run_demo.py` hoặc stack `compose.yaml`. Muốn gọi Gemini từ V2, chạy thêm `compose.yaml` với `LLM_MODE=gemini`, key trong môi trường backend và đảm bảo cùng Docker Compose project/network. Nếu không có Gemini, `/diagnose` trả SSE `LLM_UNAVAILABLE`; monitoring không dừng. Muốn gửi Telegram, đặt `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHAT_ID` trong môi trường container trước khi tạo incident; kiểm tra `/api/v2/notifications` để biết đã gửi hay thất bại.

## Lab cô lập

Chỉ chạy lab trên máy kiểm thử; đặt thêm `LAB_DB_PASSWORD`. Stack `compose.lab.yaml` có web, DNS UDP :5353, PostgreSQL và test host trên Docker network `internal`, không publish cổng.

```powershell
docker compose -f compose.monitoring.yaml -f compose.lab.yaml up --build -d --wait
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-web python -m labs.v2_lab.control web 503
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-web python -m labs.v2_lab.control web latency
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-web python -m labs.v2_lab.control web drop
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-web python -m labs.v2_lab.control web ok
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-dns python -m labs.v2_lab.control dns nxdomain
docker compose -f compose.monitoring.yaml -f compose.lab.yaml exec lab-dns python -m labs.v2_lab.control dns ok
```

Thêm device HTTP `host=lab-web,port=8080`; DNS `host=lab-dns,port=5353,path=/lab.test`; TCP database `host=lab-db,port=5432`; test host `host=lab-host,port=8081`. Tất cả phải được cấp phép và CIDR lab phải nằm trong allowlist. Dừng dịch vụ bằng `docker compose ... stop lab-web`, phục hồi bằng `start lab-web`; chỉ làm điều này trên lab cô lập. Mode `drop` đóng kết nối ứng dụng, chưa phải phép đo packet loss ở tầng mạng. Chưa có kịch bản TLS expired Docker hay netem packet loss; xem giới hạn.

## Máy chủ nội bộ / VPS qua VPN

Giữ `MONITOR_BIND_IP=127.0.0.1` nếu dashboard được truy cập bằng SSH tunnel hoặc reverse proxy trên cùng host. Nếu dùng VPN, chỉ đặt `MONITOR_BIND_IP` thành địa chỉ *giao diện VPN* sau khi xác minh firewall và TLS reverse proxy; không dùng `0.0.0.0` hay public IP. PostgreSQL/MCP không publish. Chỉ cho phép CIDR thiết bị mà tổ chức đã phê duyệt, và kiểm thử routing từ worker. Cấu hình VPS/VPN/TLS chưa được triển khai và kiểm chứng trên hạ tầng thực tế; không coi tài liệu này là chứng nhận production-ready.

## Kiểm thử

```powershell
.venv\Scripts\python.exe -m pytest tests services/mcp_tools/tests infra/tests -q -p no:cacheprovider
node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs
docker compose -f compose.monitoring.yaml -f compose.lab.yaml config --quiet
```

Xem [test report](21_TEST_REPORT_V2.md) để phân biệt kiểm thử local, PostgreSQL Docker, MCP SDK và các phần chưa kiểm chứng.
