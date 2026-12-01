# API contract V2

Base URL local: `http://127.0.0.1:8010`. Tất cả `/api/v2/*` yêu cầu `Authorization: Bearer <role-token>`; `/health` và trang `/` chỉ công khai liveness/UI shell, không trả dữ liệu thiết bị. `401` thiếu/sai token, `403` thiếu vai trò hoặc target chưa được phép, `422` input sai, `429` quá rate limit.

| Endpoint | Role tối thiểu | Kết quả |
|---|---|---|
| `GET /api/v2/devices`, `GET /api/v2/devices/{id}` | Viewer | Device và trạng thái đo gần nhất |
| `POST /api/v2/devices` | Admin | `201` device; body `name,host,service_type,port?,path?,interval_seconds?,timeout_seconds?,enabled?,authorized?` |
| `PUT /api/v2/devices/{id}` | Admin | Thay toàn bộ các field input, `200` device |
| `DELETE /api/v2/devices/{id}` | Admin | `204`; xóa lịch sử phụ thuộc |
| `POST /api/v2/devices/{id}/check` | Operator | Kết quả kiểm tra thật; chỉ khi enabled+authorized và target trong allowlist |
| `GET /api/v2/devices/{id}/checks?limit=100` | Viewer | Mới nhất trước; tối đa 500 |
| `GET /api/v2/devices/{id}/metrics?limit=100` | Viewer | Metrics lịch sử, hiện là latency ms |
| `GET /api/v2/incidents?open_only=false&limit=100` | Viewer | Lịch sử incident |
| `POST /api/v2/incidents/{id}/acknowledge` | Operator | Incident với acknowledged_at/by |
| `GET /api/v2/notifications`, `GET /api/v2/audit` | Viewer / Admin | Tình trạng gửi và audit |
| `GET /api/v2/devices/{id}/evidence` | Viewer | Bằng chứng đã lọc và assessment confirmed/missing |
| `POST /api/v2/devices/{id}/diagnose` | Operator | SSE evidence + Gateway delta/usage/done; lỗi có error/done:error |

MCP V2: `http://monitor-mcp:8011/mcp` chỉ trong Docker network, Bearer `MONITOR_MCP_TOKEN`. Tools: `list_devices()`, `get_metrics(device_id,limit)`, `get_incident_history(device_id)`, `get_http_status(device_id)`, `get_tls_certificate(device_id)`. Chúng chỉ đọc DB, yêu cầu device đang enabled+authorized và không thực hiện network probe hay thay cấu hình.

V1 `/api/v1/chat`, `/v1/plan`, `/v1/answer` và MCP Lab 7.2 không đổi. V2 không nhận định lượng packet loss từ V1/fixture.
## Bổ sung cổng quản trị

`GET /api/v2/session` yêu cầu Bearer token hợp lệ (ít nhất Viewer), trả
`{"role":"admin|operator|viewer","mode":"production|lab"}`. Vai trò được backend xác minh;
không nhận vai trò tự khai từ client. Áp dụng cùng rate limit và lỗi 401/503 hiện có.

Frontend hỗ trợ proxy cùng origin `/api/v2/*` tới `MONITOR_BASE_URL` cố định,
giữ method/status/query/body/Authorization và SSE; không chuyển cookie, không theo redirect.
Backend không kết nối được trả 503 với thông báo không chứa hostname nội bộ/secret.
Monitoring tiếp tục phục vụ API V2 trực tiếp; V1 Lab qua upstream `FRONTEND_BASE_URL`.
`/` là portal chung, `/lab/chapter7` là giao diện thực hành V1, `/lab/guide` là tài liệu.
