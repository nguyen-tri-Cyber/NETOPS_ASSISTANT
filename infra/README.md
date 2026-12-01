# Nhóm 5 – Security & Integration (`infra/`)

Phạm vi phụ trách: **Bảo mật kết nối mạng (TLS, Chứng chỉ số X.509, Wireshark, bảo vệ API Key/Private Key)** và **Điều phối tích hợp hệ thống (5 nhóm)** cho dự án NetOps Assistant (30/11–04/12/2026).

---

## 1. Cấu trúc thư mục Nhóm 5

```text
infra/
├── README.md                              # Hướng dẫn chạy, kiểm thử và demo (file này)
├── AI_LOG.md                              # Nhật ký sử dụng AI theo mẫu docs/05_DEVELOPMENT_GUIDELINES.md
├── Dockerfile                             # Cấu hình Docker dev tham khảo (tùy chọn)
├── tls_demo/                              # Bài thực hành TLS Client/Server độc lập (T11, T12)
│   ├── generate_certs.py                  # Tạo Test PKI bằng OpenSSL (CA, valid, wrong-host, untrusted, expired)
│   ├── plain_server.py                    # Server TCP plaintext (trước TLS - port 8440)
│   ├── plain_client.py                    # Client TCP plaintext
│   ├── tls_server.py                      # Server TLS 1.2+/1.3 hỗ trợ 4 profile chứng chỉ (port 8443)
│   ├── tls_client.py                      # Client TLS xác minh nghiêm ngặt CA + Hostname (không tắt verify)
│   ├── verify_tls_scenarios.py            # Kiểm chứng tự động 5 kịch bản (Plaintext, TLS, 3 chứng chỉ lỗi)
│   └── certs/                             # Chứng chỉ & khóa sinh cục bộ (đã gitignore, KHÔNG commit)
├── security_check/
│   └── scan_secrets.py                    # Quét API Key, Private Key, lộ key ở Frontend, tắt verify TLS (T13)
├── integration/
│   ├── check_integration.py               # Kiểm thử kết nối 4 service (starter-mock & live integration T10)
│   └── INTEGRATION_PLAN.md                # Lịch nối module, checklist từng cặp, mẫu báo cáo lỗi
├── https_proxy/
│   └── https_sse_proxy.py                 # [Tùy chọn] Reverse Proxy HTTPS cho WebApp (không buffer SSE)
├── docs/
│   ├── KNOWLEDGE_SUMMARY.md               # Tóm tắt kiến thức nghiên cứu phục vụ thuyết trình 5-10 phút
│   ├── WIRESHARK_GUIDE.md                 # Hướng dẫn bắt gói & đối chiếu trước/sau TLS bằng Wireshark
│   └── EVIDENCE.md                        # Bảng minh chứng kết quả thực tế (phân biệt rõ thật/mock/chưa chạy)
└── tests/
    └── test_security_and_tls.py           # Unit test tự động của Nhóm 5
```

---

## 2. Yêu cầu môi trường

- **Python** 3.13+ (đã kiểm thử trên Python 3.14.5) với các gói trong `requirements.txt` (`fastapi`, `uvicorn`, `httpx`).
- **OpenSSL** (có sẵn trên Linux/macOS hoặc đi kèm Git for Windows tại `C:\Program Files\Git\usr\bin\openssl.exe`; script tự động tìm hoặc nhận qua biến môi trường `OPENSSL_BIN`).
- **Wireshark + Npcap** (tùy chọn loopback adapter `Adapter for loopback traffic capture` khi cài trên Windows để bắt gói `127.0.0.1`).
- Không cần API Key để chạy bộ demo của Nhóm 5.

---

## 3. Hướng dẫn chạy & Demo từng phần

> Tất cả lệnh bên dưới chạy từ **thư mục gốc của repo (`NETOPS_ASSISTANT/`)**.

### Bước 1: Tạo chứng chỉ thử nghiệm bằng OpenSSL

```powershell
python infra/tls_demo/generate_certs.py
```

Lệnh này tạo 1 Test Root CA và 4 bộ chứng chỉ máy chủ trong `infra/tls_demo/certs/` (đã nằm trong `.gitignore` để không bao giờ commit private key):
- `ca.crt` / `ca.key`: Trusted Demo Root CA (`CN=NetOps-Demo-Root-CA`).
- `server.crt` / `server.key`: Chứng chỉ hợp lệ có SAN `DNS:localhost, DNS:netops.local, IP:127.0.0.1`.
- `wrong_host.crt` / `wrong_host.key`: Chứng chỉ sai hostname (`DNS:wrong.example.local`).
- `untrusted_server.crt` / `untrusted_server.key`: Chứng chỉ ký bởi CA giả mạo (`CN=Rogue-Demo-CA`).
- `expired_server.crt` / `expired_server.key`: Chứng chỉ đã hết hạn (2020).

---

### Bước 2: Demo thủ công Trước TLS (Plaintext) vs Sau TLS (Encrypted) — phục vụ bắt gói Wireshark (T11)

#### 2A. Kết nối KHÔNG mã hóa (Plaintext – cổng `8440`)
- Terminal 1:
  ```powershell
  python infra/tls_demo/plain_server.py
  ```
- Terminal 2:
  ```powershell
  python infra/tls_demo/plain_client.py
  ```
- Quan sát trên Wireshark với bộ lọc `tcp.port == 8440` → **Follow → TCP Stream**: toàn bộ JSON chứa chuỗi `PLAINTEXT_DIAGNOSTIC_PAYLOAD` hiển thị rõ ràng dạng bản rõ.

#### 2B. Kết nối CÓ mã hóa TLS 1.2+/1.3 (cổng `8443`)
- Terminal 1:
  ```powershell
  python infra/tls_demo/tls_server.py --profile valid
  ```
- Terminal 2:
  ```powershell
  python infra/tls_demo/tls_client.py --server-hostname localhost
  ```
- Kết quả mong đợi: Client in `STRICT TLS VERIFICATION PASSED` kèm giao thức `TLSv1.3`, cipher suite `TLS_AES_256_GCM_SHA384`, thông tin chứng chỉ server và phản hồi JSON.
- Quan sát trên Wireshark với bộ lọc `tcp.port == 8443` → chỉ thấy bản tin bắt tay (`Client Hello`, `Server Hello`, `Certificate`) và `Application Data` bị mã hóa hoàn toàn; **không tìm thấy** chuỗi `TLS_ENCRYPTED_DIAGNOSTIC_PAYLOAD`.

Xem chi tiết cách cấu hình Wireshark & chụp ảnh minh chứng tại [docs/WIRESHARK_GUIDE.md](docs/WIRESHARK_GUIDE.md).

---

### Bước 3: Kiểm thử 3 kịch bản Chứng chỉ KHÔNG hợp lệ (T12)

> **Quy tắc bắt buộc:** `tls_client.py` luôn bật `verify_mode = CERT_REQUIRED` và `check_hostname = True`, tuyệt đối không tắt verification.

1. **Chứng chỉ từ CA không tin cậy (`untrusted`):**
   - Terminal 1: `python infra/tls_demo/tls_server.py --profile untrusted`
   - Terminal 2: `python infra/tls_demo/tls_client.py --server-hostname localhost`
   - Expected: Bị từ chối (`unable to get local issuer certificate`, `code=20`).

2. **Chứng chỉ sai Hostname (`wrong-host`):**
   - Terminal 1: `python infra/tls_demo/tls_server.py --profile wrong-host`
   - Terminal 2: `python infra/tls_demo/tls_client.py --server-hostname localhost`
   - Expected: Bị từ chối (`Hostname mismatch, certificate is not valid for 'localhost'`, `code=62`).

3. **Chứng chỉ đã hết hạn (`expired`):**
   - Terminal 1: `python infra/tls_demo/tls_server.py --profile expired`
   - Terminal 2: `python infra/tls_demo/tls_client.py --server-hostname localhost`
   - Expected: Bị từ chối (`certificate has expired`, `code=10`).

#### Chạy kiểm chứng tự động cả 5 kịch bản (Plaintext + Valid TLS + 3 chứng chỉ lỗi):
```powershell
python infra/tls_demo/verify_tls_scenarios.py
```

---

### Bước 4: Kiểm tra bảo vệ API Key & Private Key (T13)

```powershell
python infra/security_check/scan_secrets.py
```

Script tự động kiểm tra:
- File nhạy cảm bị track trong Git (`*.key`, `*.pem`, `*.p12`, `.env` ngoài `.env.example`).
- API Key hoặc chuỗi Private Key cứng trong source/docs/evidence.
- Rò rỉ biến `LLM_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` trong `services/frontend/`.
- Lỗi vô hiệu hóa kiểm tra TLS (`verify=False`, `CERT_NONE`, `check_hostname = False`) trong mã nguồn.

---

### Bước 5: Kiểm thử tích hợp liên nhóm (T10)

- **Kiểm thử kết nối trên bộ khung Starter (Mock – chạy độc lập không cần chờ các nhóm):**
  ```powershell
  python infra/integration/check_integration.py --mode starter-mock
  ```
  *(Tự động chọn cổng trống nếu cổng mặc định 3000 đang bận; ghi rõ nhãn `STARTER-MOCK` và không thay thế T10 chạy thật.)*

- **Kiểm thử luồng chung thật khi 4 nhóm đã bật service (3000, 8000, 8001, 8002):**
  ```powershell
  python infra/integration/check_integration.py --mode live --markdown
  ```
  Script tự kiểm tra `/health` của 4 service, gửi câu hỏi qua `POST /api/v1/chat`, đọc luồng SSE và tự gắn nhãn `LIVE (REAL)` hoặc `LIVE (SIMULATED)` dựa trên cờ `simulated`.

Xem kế hoạch điều phối và mẫu báo cáo lỗi tại [integration/INTEGRATION_PLAN.md](integration/INTEGRATION_PLAN.md).

---

### Bước 6 (Tùy chọn): HTTPS Reverse Proxy cho WebApp (không buffer SSE)

> Phần mở rộng theo `checklist.txt`, **không thay thế** bài thực hành TLS Client/Server ở Bước 2–3.

1. Khởi chạy WebApp Frontend ở `http://127.0.0.1:3000` (ví dụ `python scripts/run_demo.py`).
2. Khởi chạy HTTPS Reverse Proxy:
   ```powershell
   python infra/https_proxy/https_sse_proxy.py --port 3443 --upstream http://127.0.0.1:3000
   ```
3. Kiểm tra bằng `curl` có xác minh CA (hoặc mở `https://127.0.0.1:3443`):
   ```powershell
   curl.exe --cacert infra/tls_demo/certs/ca.crt https://localhost:3443/proxy-health
   ```
   Header `X-Accel-Buffering: no` và `Cache-Control: no-cache` được giữ nguyên để SSE trả từng chunk ngay lập tức.

---

## 4. Chạy Unit Test của Nhóm 5

```powershell
python -m unittest discover -s infra/tests -t . -v
```

---

## 5. Tài liệu bàn giao liên quan

- [docs/KNOWLEDGE_SUMMARY.md](docs/KNOWLEDGE_SUMMARY.md) – Tóm tắt kiến thức TLS, X.509, Wireshark, bảo mật API Key & tích hợp.
- [docs/WIRESHARK_GUIDE.md](docs/WIRESHARK_GUIDE.md) – Hướng dẫn thực hành bắt gói Wireshark trước/sau TLS.
- [docs/EVIDENCE.md](docs/EVIDENCE.md) – Kết quả kiểm thử thực tế (Expected / Actual / Pass / Chưa chạy).
- [integration/INTEGRATION_PLAN.md](integration/INTEGRATION_PLAN.md) – Kế hoạch điều phối 5 nhóm & mẫu ghi nhận lỗi.
- [AI_LOG.md](AI_LOG.md) – Nhật ký sử dụng AI.
- Tham chiếu quy định chung: `../docs/00_HANDOFF_CHECKLIST.md`, `../docs/06_ACCEPTANCE.md`.
