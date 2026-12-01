# KỊCH BẢN THUYẾT TRÌNH & DEMO (5–10 PHÚT) – NHÓM 1 (FRONTEND)

## 1. Giới thiệu (1 phút)
- **Chào hỏi:** "Kính chào thầy cô/PM và các bạn, đại diện cho Nhóm 1 phụ trách module Frontend của dự án NetOps Assistant, hôm nay nhóm xin báo cáo kết quả nghiên cứu và triển khai giao diện tương tác với trợ lý AI."
- **Mục tiêu nhóm 1:** Xây dựng Web UI trực quan, kết nối REST API chuẩn theo API Contract v0.1, phân tích dòng dữ liệu Server-Sent Events (SSE) thời gian thực, xử lý chia cắt gói tin mạng và hiển thị kết quả chẩn đoán mạng một cách trực quan.

## 2. Trình bày kiến trúc & giải pháp kỹ thuật (2–3 phút)
- **Giao thức kết nối:** Tại sao dùng Server-Sent Events (SSE) thay vì REST truyền thống hay WebSocket? (Độ trễ nhận từ đầu tiên TTFT nhanh, một chiều từ server phù hợp LLM streaming, tiết kiệm tài nguyên mạng).
- **Vấn đề ngắt chunk mạng:** Minh họa cơ chế `createEventReader` tự xử lý ký tự UTF-8 tiếng Việt bị chia cắt qua nhiều gói tin TCP và xử lý 3 loại ngắt dòng (`\n`, `\r\n`, `\r`).
- **Khả năng chạy độc lập:** Sử dụng Mock API theo kiến trúc microservices giúp Nhóm 1 phát triển và kiểm thử độc lập mà không bị phụ thuộc vào tiến độ của Nhóm 2, 3 hay 4.

## 3. Thực hành Demo trực tiếp (3–4 phút)
1. **Khởi động dịch vụ:**
   - Mở terminal và chạy: `python -m uvicorn services.frontend.main:app --host 127.0.0.1 --port 3000` (hoặc cổng cấu hình).
   - Mở trình duyệt tại `http://127.0.0.1:3000`.
2. **Kịch bản 1: Gửi câu hỏi kiểm tra LMS (Ping + DNS + Port)**
   - Bấm vào nút gợi ý: *"LMS không truy cập được"*.
   - Bấm nút **Gửi yêu cầu** (hoặc `Ctrl + Enter`).
   - Chỉ ra cho người xem:
     - Trạng thái chuyển sang *"Đang xử lý…"*.
     - Thẻ công cụ mạng xuất hiện lần lượt: `ping_host`, `dns_lookup`, `check_port` với nhãn `[MÔ PHỎNG]`.
     - Câu trả lời AI tuôn ra theo luồng (streaming) mượt mà.
     - Thời gian đo và Request ID xuất hiện.
3. **Kịch bản 2: Hủy yêu cầu giữa chừng (AbortController)**
   - Gửi lại yêu cầu và bấm nút **Hủy** (hoặc ấn `Esc`).
   - Trạng thái chuyển ngay sang *"Đã hủy"*, ngắt kết nối HTTP stream tức thì.
4. **Kịch bản 3: Chạy test tự động**
   - Chạy lệnh: `node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs`
   - Chạy lệnh: `python -m unittest discover -s tests -p "test_*.py" -v`
   - Chỉ ra 100% test case xanh (Pass).

## 4. Kết luận & Hướng phát triển tiếp theo (1 phút)
- Nhóm 1 đã hoàn thành đầy đủ các tiêu chí bàn giao của Starter và sẵn sàng kết nối sang Agent của Nhóm 4 ngay khi Nhóm 4 bàn giao endpoint `/api/v1/chat`.
- Cảm ơn thầy cô và các bạn đã lắng nghe.
