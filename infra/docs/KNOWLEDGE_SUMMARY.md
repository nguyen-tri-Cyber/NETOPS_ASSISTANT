# Tóm Tắt Kiến Thức Nghiên Cứu – Nhóm 5 (Security & Integration)

Tài liệu tóm gọn các khái niệm cốt lõi phục vụ phần trình bày & vấn đáp (5–10 phút) của Nhóm 5 trong chủ đề **Chương 7 – Lập trình mạng cho ứng dụng AI và an toàn bảo mật**.

---

## 1. TLS (Transport Layer Security) là gì?

**TLS** (phiên bản hiện hành **TLS 1.2** và **TLS 1.3**) là giao thức mã hóa hoạt động ở tầng truyền tải/phiên (phía trên TCP), bảo vệ 3 thuộc tính an toàn cho dữ liệu truyền trên mạng:
1. **Bảo mật (Confidentiality):** Mã hóa nội dung trao đổi (ví dụ AES-256-GCM) để kẻ nghe lén trên mạng (như qua Wireshark) không đọc được bản rõ.
2. **Toàn vẹn (Integrity):** Dùng mã xác thực AEAD (GCM/Poly1305) để phát hiện mọi thay đổi/chèn gói tin trên đường truyền.
3. **Xác thực (Authentication):** Dùng chứng chỉ số X.509 để Client chắc chắn đang nói chuyện đúng với Server thật, chống tấn công **Man-in-the-Middle (MITM)**.

### Cơ chế bắt tay TLS 1.3 (1-RTT Handshake)
1. **ClientHello:** Client gửi phiên bản TLS hỗ trợ, danh sách cipher suite, tham số khóa tạm thời (ECDHE key share) và tên miền cần kết nối qua extension **SNI (Server Name Indication)**.
2. **ServerHello + Certificate + CertificateVerify + Finished:**
   - Server chọn cipher suite (ví dụ `TLS_AES_256_GCM_SHA384`), gửi key share của mình để hai bên cùng tính **khóa phiên đối xứng (session key)** qua Diffie-Hellman (đảm bảo **Forward Secrecy**).
   - Server gửi chứng chỉ số X.509 và chữ ký chứng minh sở hữu Private Key tương ứng.
3. **Client xác minh chứng chỉ & gửi Finished:** Client kiểm tra chuỗi tin cậy CA, thời hạn và hostname (SAN). Nếu hợp lệ, hai bên chuyển sang gửi **Application Data** đã mã hóa bằng khóa đối xứng.

---

## 2. Chứng chỉ số X.509 & Chuỗi tin cậy (PKI / CA)

Một chứng chỉ số X.509 gắn kết **danh tính (domain/IP)** với **khóa công khai (Public Key)** của máy chủ, được ký số bởi **Certificate Authority (CA)**:
- **Subject:** Danh tính chủ sở hữu chứng chỉ (`CN=localhost`, `O=NetOps Assistant Lab`).
- **Issuer:** Đơn vị phát hành và ký chứng chỉ (`CN=NetOps-Demo-Root-CA`).
- **Validity (`notBefore` – `notAfter`):** Khoảng thời gian chứng chỉ còn hiệu lực.
- **Subject Alternative Name (SAN):** Danh sách tên miền/IP được phép dùng chứng chỉ (`DNS:localhost, DNS:netops.local, IP:127.0.0.1`). Trình duyệt và thư viện TLS hiện đại xác minh hostname theo **SAN** (không chỉ dựa vào `CN`).

### 3 lỗi chứng chỉ kinh điển Client PHẢI từ chối (T12)
| Kịch bản | Nguyên nhân | Mã lỗi OpenSSL/Python | Nguy cơ nếu tắt verification |
|---|---|---|---|
| **Untrusted CA** | Chứng chỉ tự ký hoặc ký bởi CA lạ chưa có trong Trust Store | `code=20` (`unable to get local issuer certificate`) | Kẻ tấn công tự tạo chứng chỉ giả mạo để nghe lén MITM |
| **Wrong Hostname** | Chứng chỉ hợp lệ từ CA nhưng cấp cho domain khác (`wrong.example.local`) | `code=62` (`Hostname mismatch`) | Kẻ tấn công dùng chứng chỉ của website khác để giả danh server |
| **Expired Cert** | Ngày hiện tại vượt quá `notAfter` | `code=10` (`certificate has expired`) | Chứng chỉ cũ có thể đã bị lộ khóa hoặc không còn thuộc chủ sở hữu |

> **Nguyên tắc an toàn:** Tuyệt đối **không** dùng `verify=False`, `ssl.CERT_NONE` hoặc `check_hostname = False` để ép test vượt qua.

---

## 3. Quan sát lưu lượng với Wireshark (Trước vs Sau TLS)

- **Trước TLS (Plaintext TCP – port 8440):** Khi lọc `tcp.port == 8440` và chọn *Follow → TCP Stream*, toàn bộ gói tin JSON (`command`, `target`, `message`) hiện nguyên văn dạng chữ đọc được. Nếu hệ thống AI gửi câu hỏi, log nội bộ hoặc API Key trên kết nối không mã hóa, bất kỳ thiết bị trung gian nào trên mạng đều đọc được.
- **Sau TLS (Encrypted TCP – port 8443):** Khi lọc `tcp.port == 8443`:
  - Giai đoạn bắt tay thấy các bản tin TLS Handshake (`Content Type = 0x16`: `Client Hello`, `Server Hello`).
  - Giai đoạn trao đổi dữ liệu chỉ thấy `Application Data` (`Content Type = 0x17`) chứa byte nhị phân ngẫu nhiên — **không thể đọc được nội dung JSON hay từ khóa payload**.

---

## 4. Bảo vệ API Key & Bí mật hệ thống (T13)

Trong kiến trúc 4 dịch vụ của NetOps Assistant:
- **API Key của LLM chỉ tồn tại ở Backend (`services/llm_gateway/`)** thông qua **biến môi trường** (ví dụ `GEMINI_API_KEY` / `LLM_API_KEY`), tuyệt đối không đặt ở `services/frontend/` (vì mọi mã JavaScript/HTML đều công khai tới trình duyệt người dùng).
- **Không commit `.env`, `*.key`, `*.pem`, `*.p12`** vào Git (được bảo vệ bởi `.gitignore` và kiểm tra tự động qua `infra/security_check/scan_secrets.py`).
- **Không để lộ Key trong ảnh chụp màn hình, log lỗi, hay file `AI_LOG.md`** khi bàn giao.

---

## 5. Tích hợp hệ thống & SSE qua HTTPS

- **Kiến trúc nối 4 service:** `Frontend (3000)` → `AI Agent (8000)` → `LLM Gateway (8001)` + `MCP Tools (8002)`.
- **API Contract v0.1:** Mọi service cùng trả `/health` với `contract_version: "0.1"`; luồng chat trả về **Server-Sent Events (SSE)** theo thứ tự `meta` → `tool_start` → `tool_result` → `delta` → `done` (hoặc `error` + `done(status=error)` khi lỗi).
- **Lưu ý quan trọng khi đặt HTTPS Reverse Proxy trước SSE:** Reverse proxy phải **tắt buffering** (`X-Accel-Buffering: no`, `Cache-Control: no-cache`, truyền từng chunk `aiter_bytes()`). Nếu bật buffer, câu trả lời AI sẽ bị dồn lại đến khi xong mới hiện thay vì streaming theo thời gian thực.
