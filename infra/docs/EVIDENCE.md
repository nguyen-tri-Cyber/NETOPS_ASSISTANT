# Minh Chứng Kết Quả Kiểm Thử – Nhóm 5 (Security & Integration)

> **Nguyên tắc trung thực (theo `docs/06_ACCEPTANCE.md`):** Phân biệt rõ kiểm thử thật, kiểm thử trên bộ khung mock (`STARTER-MOCK`), và các mục chưa chạy (`Chưa chạy`). Không ghi nhận kết quả mock làm Pass cho tích hợp thật `T10`.

## 1. Môi trường thực hiện kiểm thử

- **Thời điểm ghi nhận:** 30/11/2026
- **Hệ điều hành:** Windows (PowerShell)
- **Python:** 3.14.5 (`fastapi 0.139.2`, `uvicorn 0.51.0`, `httpx 0.28.1`)
- **OpenSSL:** `OpenSSL 3.5.6 7 Apr 2026` (`C:\Program Files\Git\usr\bin\openssl.exe`)
- **Branch Git:** `nhom5/security`

---

## 2. Bảng kết quả kiểm thử chi tiết

| ID | Mục kiểm thử / Môi trường / Mock hay Thật | Expected | Actual (Ghi nhận thực tế) | Pass / Fail / Chưa chạy | Ghi chú / Lệnh tái hiện |
|---|---|---|---|---|---|
| **T01** | Chạy mới theo `infra/README.md` (Thật – module Nhóm 5) | Sinh cert, chạy demo TLS, quét secret, chạy unit test đều thành công | `generate_certs.py`, `verify_tls_scenarios.py`, `scan_secrets.py`, `unittest` (4/4) đều exit code `0` | **Pass** | `python -m unittest discover -s infra/tests -t . -v` |
| **T11-A** | Plaintext TCP Client/Server + WireTap loopback (Thật – lưu lượng mẫu tổng hợp) | Dữ liệu JSON đọc được dạng bản rõ trên đường truyền | Bắt được `163B` client→server; chuỗi `PLAINTEXT_DIAGNOSTIC_PAYLOAD` xuất hiện trực tiếp trong byte TCP bản rõ (`marker_in_plaintext=True`) | **Pass** | `python infra/tls_demo/verify_tls_scenarios.py` |
| **T11-B** | TLS 1.3 Client/Server với CA & SAN hợp lệ + WireTap loopback (Thật – OpenSSL 3.5.6) | Bắt tay TLS thành công; byte đầu là TLS Handshake (`0x16`); payload không đọc được trên wire | Đàm phán `TLSv1.3`, cipher `TLS_AES_256_GCM_SHA384`, wire `3365B`, byte đầu `0x16`, `marker_hidden=True` | **Pass** | `python infra/tls_demo/verify_tls_scenarios.py` |
| **T11-WS** | Bắt gói giao diện GUI Wireshark trên Npcap Loopback (Thật – thủ công) | Có ảnh chụp màn hình Follow TCP Stream trước/sau TLS | Chưa cài Wireshark GUI trên máy chạy kiểm thử tự động; đã có hướng dẫn chi tiết tại `infra/docs/WIRESHARK_GUIDE.md` để thành viên chụp ảnh minh chứng | **Chưa chạy** | Xem `infra/docs/WIRESHARK_GUIDE.md` |
| **T12-A** | Chứng chỉ ký bởi CA không tin cậy (`untrusted`) (Thật – OpenSSL) | Client từ chối kết nối, không tắt verification | Bị từ chối: `unable to get local issuer certificate (code=20)`; server ghi nhận `TLSV1_ALERT_UNKNOWN_CA` | **Pass** | `python infra/tls_demo/verify_tls_scenarios.py` |
| **T12-B** | Chứng chỉ sai Hostname (`wrong-host`: `wrong.example.local` khi kết nối `localhost`) (Thật – OpenSSL) | Client từ chối do lệch SAN/Hostname | Bị từ chối: `Hostname mismatch, certificate is not valid for 'localhost'. (code=62)`; server ghi nhận `SSLV3_ALERT_BAD_CERTIFICATE` | **Pass** | `python infra/tls_demo/verify_tls_scenarios.py` |
| **T12-C** | Chứng chỉ đã hết hạn (`expired`: `2020-01-01`–`2020-01-02`) (Thật – OpenSSL) | Client từ chối chứng chỉ hết hạn | Bị từ chối: `certificate has expired (code=10)`; server ghi nhận `SSLV3_ALERT_CERTIFICATE_EXPIRED` | **Pass** | `python infra/tls_demo/verify_tls_scenarios.py` |
| **T13** | Kiểm tra API Key, Private Key, lộ key Frontend và tắt verify TLS (Thật – toàn repo) | 0 lỗi rò rỉ bí mật trong working tree và Git index; scanner phát hiện đúng mẫu giả trong unit test | Quét toàn repo trả `0` cảnh báo (`[PASS] T13`); unit test xác nhận phát hiện đủ 4 loại vi phạm trên thư mục tạm | **Pass** | `python infra/security_check/scan_secrets.py` |
| **INT-STARTER** | Kết nối 4 service (`Frontend → Agent → LLM → Tools`) trên bộ khung **STARTER-MOCK** | 4 `/health` contract v0.1, SSE đủ 3 tool mock, reject input xấu, báo lỗi khi LLM tắt | Cả 7/7 ca `INT-01`..`INT-07` Pass (`simulated=True`); lưu ý cổng `3000` đang bị tiến trình khác trên máy chiếm nên script tự chọn cổng trống thay thế | **Pass (Mock only)** | `python infra/integration/check_integration.py --mode starter-mock` |
| **T10** | Luồng chung **THẬT**: UI (G1) → Agent (G4) → LLM thật (G2) → MCP thật (G3) → UI | Ít nhất 1 câu hỏi chạy xuyên suốt với `simulated=false`, câu trả lời dựa trên kết quả tool thật | Chờ phiên tích hợp liên nhóm 02/12–03/12 khi 4 nhóm ghép nhánh hoàn chỉnh | **Chưa chạy** | `python infra/integration/check_integration.py --mode live --markdown` |
| **OPT-HTTPS** | Reverse Proxy HTTPS cho WebApp không buffer SSE (Tùy chọn) | Endpoint `/proxy-health` trả `sse_buffering=false`; `/api/v1/chat` có header `X-Accel-Buffering: no` | Unit test `test_proxy_health_and_sse_headers` đạt (`HTTP 200`, `text/event-stream`, `X-Accel-Buffering: no`) | **Pass (Optional)** | `infra/https_proxy/https_sse_proxy.py` |

---

## 3. Lỗi/Vấn đề đã phát hiện & hướng xử lý

1. **Xung đột cổng `3000` cục bộ:** Khi chạy `scripts/smoke_test.py`, cổng `3000` trên máy đang bị một tiến trình ứng dụng khác chiếm nên báo `RuntimeError: not ready: 3000`.
   - **Hướng xử lý:** Trong `infra/integration/check_integration.py` (chế độ `starter-mock`), script tự kiểm tra cổng rảnh trước khi khởi chạy để tránh xung đột; khi demo chung với lớp cần đảm bảo 4 cổng `3000, 8000, 8001, 8002` còn trống.
2. **Minh chứng Wireshark GUI (`T11-WS`):** Đã kiểm chứng ở mức byte TCP bằng `LoopbackWireTap` trong `verify_tls_scenarios.py`, nhưng cần bổ sung ảnh chụp màn hình từ ứng dụng **Wireshark GUI** theo `infra/docs/WIRESHARK_GUIDE.md` trước hạn 04/12.
3. **Tích hợp thật (`T10`):** Cần phối hợp Leader G1, G2, G3, G4 chạy lệnh `check_integration.py --mode live --markdown` trong buổi ghép hệ thống ngày 02/12–03/12 và cập nhật kết quả thực tế vào bảng trên.
