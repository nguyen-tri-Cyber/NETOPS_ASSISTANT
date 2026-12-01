# Báo cáo kết quả Lab 7.1 — LLM HTTP, SSE Streaming & Retry/Backoff

- Thời điểm chạy: `2026-12-01T14:23:45.111181+00:00`
- Model thật: `gemini-3.5-flash-lite` (API key đọc từ biến môi trường / `.env`, không ghi vào báo cáo)
- Đơn giá tham chiếu chính thức (`ai.google.dev/gemini-api/docs/pricing`): Paid Tier `$0.30 / 1M` input, `$2.50 / 1M` output (Free Tier `$0`).

## 1. Bảng số đo thực tế

| Kịch bản | Chế độ | Model / Server | TTFT (ms) | Tổng thời gian (ms) | Input tokens | Output tokens | Chi phí ước tính (Paid Tier equiv USD) | Số lần gọi |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Non-stream thật | non-stream | `gemini-3.5-flash-lite` | N/A | 1235.0 | 38 | 47 | `0.0001289` (Free Tier: `$0`) | 1 |
| SSE Stream thật | stream | `gemini-3.5-flash-lite` | 953.0 | 1125.0 | 29 | 89 | `0.0002312` (Free Tier: `$0`) | 1 |
| Mô phỏng 429→503→200 | stream (local fault server) | `mock-fault-sim` | 735.0 | 766.0 | 24 | 8 | 5.6e-06 | 3 |
| Mô phỏng Timeout→200 | non-stream (local fault server) | `mock-fault-sim` | N/A | 500.0 | 24 | 5 | `null` | 2 |

## 2. Chi tiết thử lại (Exponential Backoff + Jitter + Retry-After)

| Kịch bản | Lần thử | HTTP Status / Lỗi | Thời gian chờ trước khi thử lại (s) | Ghi chú |
|---|---:|---|---:|---|
| 429/503 | 1 | 429 | 0.25 | HTTP 429 |
| 429/503 | 2 | 503 | 0.2013 | HTTP 503 |
| Timeout | 1 | timeout | 0.0628 | ReadTimeout |

- Kiểm chứng lỗi không thử lại (`401 Unauthorized`): **PASS** (server nhận `1` request).
- Kiểm chứng không phát lại SSE khi ngắt giữa luồng (`partial_drop`): **PASS** (server nhận `1` request, không retry).

## 3. Trích xuất nội dung phản hồi thật

- **Non-stream:** Cổng 443 được sử dụng cho giao thức bảo mật HTTPS (HTTP Secure). Dịch vụ này dùng để mã hóa lưu lượng web giữa trình duyệt và máy chủ, đảm bảo an toàn cho việc truyền dữ liệu.
- **Stream SSE:** 3 bước bắt tay TCP (TCP 3-way handshake) để thiết lập kết nối:

1. **SYN:** Client gửi gói tin SYN đến Server để yêu cầu kết nối.
2. **SYN-ACK:** Server nhận được, phản hồi bằng gói tin SYN-ACK (chấp nhận và đồng bộ).
3. **ACK:** Client gửi lại gói tin ACK xác nhận, kết nối được thiết lập thành công...
