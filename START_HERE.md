# Chạy NetOps Assistant bằng Docker

## Máy đang dùng dự án

Mở Docker Desktop (Linux containers), mở terminal trong thư mục chứa `compose.yaml` và chạy:

```sh
docker compose up -d --build --wait
```

Mở **http://localhost:8010**, đăng nhập bằng `NETOPS_ADMIN_USERNAME` và
`NETOPS_ADMIN_PASSWORD` trong `.env`. Compose tự build image, khởi động PostgreSQL,
chạy migration và khởi động portal, AI, MCP cùng các worker.

## Chuyển sang máy mới

1. Cài Docker Engine/Desktop có Docker Compose v2, bật Docker và kết nối Internet để tải image/thư viện.
2. Giải nén `netops-assistant-docker.zip`, mở thư mục `netops-assistant`.
3. Tạo `.env` từ `.env.example` bằng trình soạn thảo. Điền `MONITOR_DB_PASSWORD`
   (dùng chuỗi chữ/số ngẫu nhiên để tương thích URL database), `NETOPS_ADMIN_USERNAME`,
   `NETOPS_ADMIN_PASSWORD` (ít nhất 12 ký tự), `NETOPS_INTERNAL_TOKEN` và `MONITOR_MCP_TOKEN`.
   Hai token phải là hai chuỗi ngẫu nhiên riêng. Điền thông tin Zoho hoặc chọn
   `LLM_MODE=gemini` và điền `GEMINI_API_KEY`, `GEMINI_MODEL`.
4. Thiết lập tunnel và các file key theo [hướng dẫn ChatGPT MCP](docs/CHATGPT_MCP.md#chạy-trên-windows).
   Bản Compose thống nhất chứa cả hai dịch vụ ChatGPT nên cần bước này trước lần chạy đầu.
5. Chạy đúng lệnh Docker ở trên. Từ lần sau tiếp tục dùng cùng lệnh này.

Có thể sinh mật khẩu/token bằng Docker, không cần cài Python trên host:

```sh
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_hex(32))"
```

Thiết lập `.env` chỉ cần làm một lần trên máy mới. Gói ZIP không chứa `.env`, khóa AI,
database, log, backup hay môi trường Python của máy nguồn. Máy mới sẽ có database mới;
muốn chuyển dữ liệu hiện có, làm theo [backup và restore](docs/DEPLOYMENT.md#backup-và-restore).

Nếu giám sát mạng LAN/VM, đặt `MONITOR_ALLOWED_NETWORKS` theo CIDR mạng được phép;
máy chạy Docker phải có đường mạng tới các thiết bị. Không cần cấu hình Telegram nếu chưa dùng.
Tham khảo [Zoho/OAuth](docs/ZOHO_QUICKML.md) hoặc [triển khai và HTTPS](docs/DEPLOYMENT.md).

## Vận hành

```sh
docker compose ps
docker compose logs --tail 80 monitor-api agent llm
docker compose stop
docker compose down
```

Dữ liệu nằm trong volume `netops-product_monitor_pgdata` và được giữ lại khi dừng/chạy lại.
Không dùng `docker compose down -v` nếu muốn giữ dữ liệu.
