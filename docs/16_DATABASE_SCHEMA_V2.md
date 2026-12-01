# Database schema V2

Migration: `alembic upgrade head` với `MONITOR_DATABASE_URL=postgresql+psycopg://...`.

| Bảng | Khóa/quan hệ | Trường chính |
|---|---|---|
| `devices` | `id` PK, `name` unique | host, service_type, port, path, interval_seconds, timeout_seconds, enabled, authorized, status, next_check_at, created_at |
| `check_results` | `id` PK, `device_id` FK | checked_at, ok, latency_ms, http_status, cert_expires_at, error_code, detail |
| `metrics` | `id` PK, `device_id` FK | measured_at, name, value, unit; hiện chỉ ghi latency khi đo được |
| `incidents` | `id` PK, `device_id` FK; partial unique index khi `recovered_at IS NULL` | opened_at, recovered_at, acknowledged_at/by, severity, failure_count, recovery_count, summary |
| `notifications` | `id` PK, `incident_id` FK; unique `(incident_id,event,channel)` | status, attempts, last_error, created_at, sent_at |
| `audit_logs` | `id` PK | occurred_at, actor, action, object_type/id, detail JSON |
| `api_users` | `id` PK, `username` unique | reserved schema; chưa được dùng bởi auth role-token hiện tại |

FK tới device có `ON DELETE CASCADE`; xóa device cũng xóa checks/metrics/incidents và notifications liên quan. Audit log không cascade để giữ dấu vết thao tác. Hiện chưa có retention/partition; dữ liệu sẽ tăng theo số lượng thiết bị và chu kỳ.

Migration `0001_initial` tạo schema từ SQLAlchemy metadata hiện hành; trước khi nâng cấp schema nhiều phiên bản cần đổi sang migration khai báo bất biến và thử upgrade/downgrade trên bản sao dữ liệu. Không chạy downgrade trên dữ liệu thật.
