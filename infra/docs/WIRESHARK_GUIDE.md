# Hướng Dẫn Bắt Gói Wireshark – Đối Chiếu Trước & Sau TLS (T11)

Tài liệu hướng dẫn từng bước thực hành Wireshark trên máy Windows/Linux/macOS để thu thập minh chứng dữ liệu trước và sau mã hóa TLS.

> **Lưu ý an toàn:** Chỉ bắt gói lưu lượng loopback (`127.0.0.1`) của ứng dụng demo mẫu (`plain_server`/`tls_server`). **Không** bắt gói mạng công ty/trường học trái phép và **không** chụp ảnh chứa API Key thật hay Private Key.

---

## 1. Chuẩn bị

1. Cài đặt **Wireshark** (khi cài trên Windows, nhớ tích chọn **Npcap** và tùy chọn **Support loopback traffic ("Npcap Loopback Adapter")**).
2. Sinh chứng chỉ thử nghiệm nếu chưa có:
   ```powershell
   python infra/tls_demo/generate_certs.py
   ```
3. Mở Wireshark và chọn giao diện mạng:
   - **Windows:** `Adapter for loopback traffic capture`
   - **Linux:** `lo` (Loopback)
   - **macOS:** `lo0`

---

## 2. Kịch bản A – Quan sát lưu lượng TRƯỚC mã hóa (Plaintext, cổng `8440`)

1. Trong Wireshark, bấm **Start capturing packets** (biểu tượng vây cá xanh) trên giao diện Loopback.
2. Nhập bộ lọc hiển thị (Display Filter):
   ```text
   tcp.port == 8440
   ```
3. Mở 2 cửa sổ PowerShell tại thư mục gốc repo:
   - Terminal 1: `python infra/tls_demo/plain_server.py`
   - Terminal 2: `python infra/tls_demo/plain_client.py`
4. Trong Wireshark, bấm chuột phải vào gói tin TCP có cờ `[PSH, ACK]` → chọn **Follow → TCP Stream**.
5. **Kết quả quan sát cần chụp ảnh minh chứng:**
   - Toàn bộ JSON gửi từ client (`"message": "PLAINTEXT_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443"`) và phản hồi từ server (`"summary": "PLAINTEXT_RESPONSE_VISIBLE_IN_WIRESHARK"`) hiển thị rõ 100% dưới dạng text đọc được.

---

## 3. Kịch bản B – Quan sát lưu lượng SAU mã hóa (TLS 1.3, cổng `8443`)

1. Giữ nguyên phiên bắt gói (hoặc bấm Restart capture) trên giao diện Loopback.
2. Đổi Display Filter thành:
   ```text
   tcp.port == 8443
   ```
   *(Hoặc `tcp.port == 8443 && tls` để chỉ xem các bản tin TLS.)*
3. Mở 2 cửa sổ PowerShell:
   - Terminal 1: `python infra/tls_demo/tls_server.py --profile valid`
   - Terminal 2: `python infra/tls_demo/tls_client.py --server-hostname localhost`
4. Quan sát danh sách gói tin trong Wireshark:
   - Thấy chuỗi bắt tay TLS: `Client Hello` (mở rộng mục `Extension: server_name` sẽ thấy SNI `localhost`), `Server Hello`, `Change Cipher Spec`, và các gói `Application Data`.
5. Bấm chuột phải vào gói `Application Data` → chọn **Follow → TCP Stream**:
   - **Kết quả quan sát cần chụp ảnh minh chứng:**
     - Phần dữ liệu ứng dụng là các byte mã hóa không đọc được.
     - Thử dùng chức năng **Find** (`Ctrl+F`) trong cửa sổ Follow TCP Stream tìm chuỗi `TLS_ENCRYPTED_DIAGNOSTIC_PAYLOAD` → **Không tìm thấy** (chứng minh dữ liệu đã được mã hóa trên đường truyền).

---

## 4. Kịch bản C – Quan sát gói tin TLS Alert khi chứng chỉ không hợp lệ (T12)

1. Giữ Display Filter `tcp.port == 8443 && tls`.
2. Chạy server với chứng chỉ không tin cậy hoặc sai hostname:
   - Terminal 1: `python infra/tls_demo/tls_server.py --profile untrusted`
   - Terminal 2: `python infra/tls_demo/tls_client.py --server-hostname localhost`
3. Trong Wireshark sẽ thấy gói **`Alert (Level: Fatal, Description: Unknown CA)`** (hoặc `Bad Certificate` / `Certificate Expired`) do Client gửi lên để ngắt kết nối ngay trong giai đoạn Handshake — **không hề có gói `Application Data` nào được truyền đi**.

---

## 5. Lưu minh chứng

- Chụp 3 ảnh màn hình (Plaintext Follow TCP Stream, TLS Handshake + Encrypted Application Data, TLS Fatal Alert khi chứng chỉ lỗi) lưu vào `infra/docs/screenshots/` (đảm bảo không lộ thông tin cá nhân, key thật hay đường dẫn nhạy cảm).
- Cập nhật link ảnh vào bảng [EVIDENCE.md](EVIDENCE.md).
