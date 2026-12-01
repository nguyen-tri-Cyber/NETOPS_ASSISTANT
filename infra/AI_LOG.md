# Nhật Ký Sử Dụng AI – Nhóm 5 (Security & Integration)

Mẫu chuẩn theo `docs/05_DEVELOPMENT_GUIDELINES.md`. Không đưa API Key, private key hay dữ liệu nội bộ nhạy cảm vào prompt/log.

| Ngày | Công cụ/phiên bản | Prompt quan trọng (đã bỏ bí mật) | Phần AI hỗ trợ | Sai sót/phần sửa | Cách kiểm chứng |
|---|---|---|---|---|---|
| 30/11/2026 | Antigravity AI Assistant | Đọc `checklist.txt`, `infra/README.md`, `docs/00_HANDOFF_CHECKLIST.md` và triển khai đầy đủ nhiệm vụ Nhóm 5 trên branch `nhom5/security` | Thiết kế và sinh mã bộ demo TLS (`generate_certs.py`, `plain_server/client`, `tls_server/client`, `verify_tls_scenarios.py`), bộ quét bí mật (`scan_secrets.py`), công cụ kiểm thử tích hợp (`check_integration.py`), proxy HTTPS không buffer SSE và bộ tài liệu hướng dẫn | 1) Lệnh `openssl req -x509 -extfile` báo lỗi trên OpenSSL 3.5.6 → sửa sang `-addext`. 2) `unittest discover -s infra/tests` báo chưa phải package → bổ sung `__init__.py` trong `infra/`. 3) Sửa lỗi chuỗi định dạng trong output `INT-01`. | Chạy thật `generate_certs.py` (OpenSSL 3.5.6), `verify_tls_scenarios.py` (5/5 kịch bản Pass), `scan_secrets.py` (T13 Pass), `check_integration.py --mode starter-mock` (7/7 Pass) và `unittest` (4/4 Pass). |
