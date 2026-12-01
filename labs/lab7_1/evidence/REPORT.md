# Báo cáo kết quả Lab 7.1 — LLM HTTP, SSE Streaming & Retry/Backoff

- Thời điểm chạy: `2026-12-01T13:59:54.287200+00:00`
- Model thật: `gemini-3.5-flash-lite` (API key đọc từ biến môi trường / `.env`, không ghi vào báo cáo)

## 1. Bảng số đo thực tế

| Kịch bản | Chế độ | Model / Server | TTFT (ms) | Tổng thời gian (ms) | Input tokens | Output tokens | Chi phí USD | Số lần gọi |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Non-stream thật | non-stream | `gemini-3.5-flash-lite` | N/A | 1297.0 | 38 | 41 | `null` (chưa cấu hình đơn giá) | 1 |
| SSE Stream thật | stream | `gemini-3.5-flash-lite` | 1109.0 | 1187.0 | 29 | 89 | `null` (chưa cấu hình đơn giá) | 1 |
| Mô phỏng 429→503→200 | stream (local fault server) | `mock-fault-sim` | 734.0 | 766.0 | 24 | 8 | 5.6e-06 (đơn giá minh họa 0.10/0.40 USD/1M) | 3 |

## 2. Chi tiết thử lại (Exponential Backoff + Jitter + Retry-After)

| Lần thử | HTTP Status | Thời gian chờ trước khi thử lại (s) | Ghi chú |
|---:|---:|---:|---|
| 1 | 429 | 0.25 | HTTP 429 |
| 2 | 503 | 0.2013 | HTTP 503 |

- Kiểm chứng lỗi không thử lại (`401 Unauthorized`): **PASS** (server nhận đúng `1` request, dừng ngay không retry).

## 3. Trích xuất nội dung phản hồi thật

- **Non-stream:** Cổng 443 được sử dụng cho dịch vụ HTTPS (Hypertext Transfer Protocol Secure). Nó đảm bảo việc truyền tải dữ liệu mã hóa và bảo mật giữa trình duyệt web và máy chủ.
- **Stream SSE:** 3 bước bắt tay TCP (TCP 3-way handshake) để thiết lập kết nối:

1. **SYN:** Client gửi gói tin SYN đến Server để yêu cầu kết nối.
2. **SYN-ACK:** Server nhận được, phản hồi bằng gói tin SYN-ACK (chấp nhận và đồng bộ).
3. **ACK:** Client gửi lại gói tin ACK xác nhận, kết nối được thiết lập thành công...
