# HƯỚNG DẪN VẬN HÀNH MODULE FRONTEND (NHÓM 1)

## 1. Giới thiệu tổng quan
Module Frontend chịu trách nhiệm cung cấp giao diện người dùng (Web UI) tương tác với Trợ lý AI chẩn đoán mạng (**NetOps Assistant**).
- **Phạm vi quản lý:** `services/frontend/`
- **Giao thức kết nối:** REST API (`POST /api/v1/chat`, `GET /health`, `GET /`)
- **Kiểu dữ liệu luồng:** Server-Sent Events (SSE) `text/event-stream; charset=utf-8`

## 2. Tính năng chính đã hoàn thiện
1. **Giao diện hiện đại & trực quan:**
   - Hộp thoại nhập câu hỏi tối đa 2.000 ký tự với bộ đếm thời gian thực.
   - Các nút gợi ý câu hỏi mẫu nhanh (Kiểm tra LMS, DNS, Cổng 443, Đọc Log).
   - Nút gửi yêu cầu và nút **Hủy (Abort)** dùng `AbortController`.
   - Phím tắt tiện lợi: `Ctrl + Enter` để gửi yêu cầu, `Esc` để hủy luồng.
2. **Hiển thị câu trả lời dạng Streaming:**
   - Đọc và ghép các sự kiện `delta` theo đúng thứ tự thời gian thực.
   - Xử lý mượt mà UTF-8 đa byte và ngắt chunk tại biên ký tự tiếng Việt.
3. **Trực quan hóa kết quả công cụ mạng (Network Tools Visualizer):**
   - Thẻ hiển thị trực quan các công cụ mạng (`ping_host`, `dns_lookup`, `check_port`, `read_log`).
   - Nhãn trạng thái rõ ràng: Thành công / Thất bại, huy hiệu `[MÔ PHỎNG]` hoặc `[THỰC TẾ]`.
   - Hộp mở rộng kiểm tra JSON thô phục vụ kiểm thử và chấm điểm kỹ thuật.
4. **Hỗ trợ 2 chế độ hoạt động:**
   - **Mock Mode (Mặc định):** Chạy độc lập hoàn toàn, không phụ thuộc Nhóm 2, 3, 4. Dữ liệu từ fixture nội bộ.
   - **Connected Mode:** Proxy trực tiếp tới dịch vụ Agent của Nhóm 4 qua biến môi trường `AGENT_BASE_URL`.

## 3. Hướng dẫn cài đặt & Khởi chạy Local

### Yêu cầu môi trường
- Python 3.9+
- Các gói thư viện: `fastapi`, `uvicorn`, `httpx`, `pydantic` (đã có trong `requirements.txt`)
- Node.js (khuyến nghị cho chạy test JS: v18+)

### Khởi chạy dịch vụ độc lập (Mock Mode)
Mở terminal tại thư mục gốc dự án:
```powershell
# Chạy trực tiếp module Frontend với mock mặc định (cổng 3000 hoặc PORT tùy chọn)
python -m uvicorn services.frontend.main:app --host 127.0.0.1 --port 3000 --reload
```
Nếu cổng 3000 đang bận bởi ứng dụng khác, có thể chỉ định cổng khác (ví dụ 3005):
```powershell
$env:PORT="3005"
python -m uvicorn services.frontend.main:app --host 127.0.0.1 --port 3005 --reload
```
Truy cập trình duyệt: [http://127.0.0.1:3000](http://127.0.0.1:3000) (hoặc cổng tương ứng).

### Khởi chạy ở chế độ kết nối Agent (Connected Mode)
Khi Nhóm 4 đã bật Agent tại cổng 8000:
```powershell
$env:FRONTEND_MODE="connected"
$env:AGENT_BASE_URL="http://127.0.0.1:8000"
python -m uvicorn services.frontend.main:app --host 127.0.0.1 --port 3000 --reload
```

## 4. Kiểm thử tự động (Automated Testing)

### Kiểm thử Unit Test Python
```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```
Kiểm tra:
- `/health`: Mã trạng thái 200, schema hợp lệ.
- `/`: Phục vụ HTML giao diện đúng chuẩn.
- `/api/v1/chat`: Luồng SSE đầy đủ `meta`, `tool_start`, `tool_result`, `delta`, `usage`, `done`.
- Từ chối dữ liệu đầu vào không hợp lệ (mã 422).

### Kiểm thử Bộ phân tích SSE (JavaScript Node Test)
```powershell
node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs
```
Kiểm tra:
- Chia cắt chunk qua các loại xuống dòng: LF (`\n`), CRLF (`\r\n`), CR (`\r`).
- Chia cắt ký tự tiếng Việt đa byte UTF-8 tại từng byte đơn lẻ.
- Xử lý luồng ngắt bất thường khi thiếu sự kiện `done`.
- Bắt lỗi và thông báo trạng thái `AGENT_UNAVAILABLE`.
