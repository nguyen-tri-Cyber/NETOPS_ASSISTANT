# Kiến trúc V2

```mermaid
flowchart LR
  B[Browser V2 dashboard] -->|loopback/VPN + bearer| API[monitor-api :8010]
  API --> DB[(PostgreSQL)]
  W[monitor-worker] -->|lease due devices| DB
  W -->|ICMP/DNS/TCP/HTTP/TLS| N[Allowlisted network / isolated lab]
  W -->|checks + incident state| DB
  Q[monitor-notify] -->|pending events| DB
  Q -->|HTTPS| TG[Telegram]
  MCP[monitor-mcp :8011 private] -->|read only| DB
  API -->|filtered evidence /v1/answer SSE| L[Existing Gemini Gateway]
  OLD[Chapter 7 frontend/agent/MCP/TLS] -.->|unchanged| L
```

API, worker, notification sender và MCP là các process độc lập. PostgreSQL là nguồn trạng thái duy nhất; không đo hay thay đổi trạng thái qua LLM. Worker claim thiết bị đến hạn bằng `SELECT ... FOR UPDATE SKIP LOCKED`, đặt lease trước khi đo, sau đó ghi check, latency metric và chuyển trạng thái incident trong cùng transaction. Nếu worker chết giữa check, lease hết hạn rồi tác vụ được thử lại. Notification có unique key `(incident_id,event,channel)` và gửi ít nhất một lần; crash đúng thời điểm gửi có thể tạo duplicate bên Telegram.

Luồng AI đọc tối đa 10 check và 5 incident, gửi alias `device-N`, loại service, timestamp, latency/status/error code; host/IP, HTTP body, secret và log thô bị loại. API trả SSE `evidence`, sau đó Gateway trả `delta/usage/done` hoặc `error/done:error`. Khi Gateway mất kết nối, worker và sender vẫn chạy.

Mạng Compose mặc định chỉ publish API lên `127.0.0.1:8010`; PostgreSQL/MCP/worker/sender không publish. `compose.lab.yaml` thêm mạng `internal: true` và 4 dịch vụ lab; monitor API/worker được gắn vào mạng đó khi chạy overlay. Không mount Docker socket.
