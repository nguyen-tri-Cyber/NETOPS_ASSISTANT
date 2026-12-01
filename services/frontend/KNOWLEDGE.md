# TỔNG HỢP KIẾN THỨC NGHIÊN CỨU – NHÓM 1 (FRONTEND)

## I. Giao tiếp giữa Frontend và Backend trong Hệ thống AI

### 1. So sánh các cơ chế truyền nhận dữ liệu
Trong các hệ thống AI tương tác, mô hình ngôn ngữ lớn (LLM) và các agent cần thời gian suy nghĩ và gọi công cụ. Người dùng không thể chờ đợi toàn bộ câu trả lời hoàn tất mới nhận kết quả.
- **REST API truyền thống (Request - Response đồng bộ):** Client gửi yêu cầu, server xử lý toàn bộ rồi trả lời một lần (JSON). Nhược điểm là độ trễ nhận byte đầu tiên (Time To First Token - TTFT) rất cao, gây cảm giác ứng dụng bị treo.
- **WebSocket:** Giao thức full-duplex hai chiều qua TCP. Rất mạnh mẽ nhưng cồng kềnh với kịch bản chỉ cần server đẩy luồng trả lời một chiều từ trên xuống; đòi hỏi hạ tầng giữ kết nối phức tạp hơn.
- **Server-Sent Events (SSE) qua HTTP:** Giao thức chuẩn hóa của W3C/WHATWG, cho phép server đẩy các sự kiện dạng text liên tục tới client qua một kết nối HTTP duy nhất.
  - Header: `Content-Type: text/event-stream; charset=utf-8`
  - Ưu điểm: Tương thích hoàn toàn với HTTP/1.1 và HTTP/2, hỗ trợ kiểm soát phân mảnh chunking, đơn giản, dễ debug.

### 2. Cấu trúc chuẩn của một gói tin SSE
Mỗi sự kiện gồm nhiều trường, kết thúc bằng hai dấu xuống dòng (`\n\n`):
```text
event: <tên_sự_kiện>
data: <nội_dung_dữ_liệu_json_hoặc_text>

```
Các loại sự kiện trong API Contract v0.1 của NetOps Assistant:
1. `meta`: Khởi tạo phiên, cung cấp `request_id`, cờ `simulated` (true/false) và `contract_version`.
2. `tool_start`: Báo hiệu Agent bắt đầu gọi công cụ (`call_id`, `name`, `arguments`).
3. `tool_result`: Kết quả thực thi công cụ trả về (`call_id`, `name`, `ok`, `simulated`, `data`, `error`).
4. `delta`: Từng mẩu từ/ký tự câu trả lời của AI (`text`).
5. `usage`: Thống kê token và chi phí (`input_tokens`, `output_tokens`, `cost_usd`).
6. `error`: Thông báo lỗi có cấu trúc (`code`, `message`).
7. `done`: Kết thúc luồng (`status: ok` hoặc `error`).

---

## II. Kỹ thuật Đọc luồng SSE trên Trình duyệt (Event Reader & Chunking)

### 1. Tại sao không dùng `EventSource` nguyên bản của trình duyệt?
API `EventSource` tiêu chuẩn của JavaScript chỉ hỗ trợ phương thức `GET` và không cho phép gửi request body dạng JSON. Để gửi câu hỏi người dùng qua `POST /api/v1/chat`, Frontend phải sử dụng `fetch()` kết hợp với `ReadableStreamDefaultReader` từ `response.body.getReader()`.

### 2. Thách thức phân mảnh mạng (Network Chunking & Byte Boundaries)
Dữ liệu truyền qua socket TCP bị phân mảnh thành các gói tin (packets/chunks) có kích thước ngẫu nhiên. Điều này dẫn tới:
- Dấu ngắt dòng (`\r\n`) có thể bị chia đôi: `\r` nằm ở cuối chunk trước, `\n` nằm ở đầu chunk sau.
- Ký tự UTF-8 đa byte (tiếng Việt có dấu như `ạ, ế, ổ...` chiếm 2-3 bytes) có thể bị cắt ngang giữa hai chunk.
- Nếu giải mã hoặc phân tích sai, chuỗi sẽ bị lỗi font (``), hoặc mất sự kiện.

### 3. Giải pháp `createEventReader` đã triển khai
1. Sử dụng `TextDecoder({ stream: true })` để giải mã dòng byte UTF-8 mượt mà mà không làm hỏng ký tự đa byte ở biên chunk.
2. Bộ đệm tích lũy `buffer`: Lưu trữ chuỗi chưa hoàn thành, chỉ cắt dòng khi tìm thấy `\r\n`, `\n` hoặc `\r`.
3. Kiểm tra trường hợp đặc biệt của trailing `\r`: Nếu ký tự cuối cùng của chunk là `\r`, hoãn xử lý để chờ byte tiếp theo của chunk sau.
4. Tách và tập hợp dữ liệu nhiều dòng (`data:`) trước khi `JSON.parse()`.
5. Đảm bảo kết thúc luồng an toàn: Khi `reader.read()` trả về `done: true`, gọi `accept(decoder.decode(), true)` để xả sạch bộ đệm còn sót lại.

---

## III. Cơ chế Hủy yêu cầu (Request Cancellation) với `AbortController`
Trong mạng máy tính, khi người dùng không còn nhu cầu chờ hoặc server phản hồi quá lâu:
- Frontend khởi tạo `const controller = new AbortController()`.
- Gắn `signal: controller.signal` vào lời gọi `fetch()`.
- Khi người dùng bấm nút **Hủy** hoặc ấn phím **Esc**, gọi `controller.abort()`.
- Kết nối HTTP stream bị đóng ngay lập tức, giải phóng tài nguyên CPU và bộ nhớ cả ở client lẫn server.
