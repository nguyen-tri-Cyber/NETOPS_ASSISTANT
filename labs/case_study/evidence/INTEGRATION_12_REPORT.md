# Báo cáo kiểm thử tích hợp toàn hệ thống (12 Kịch bản E2E)

- Thời điểm chạy: `2026-12-01T14:35:43.250102+00:00`
- Commit Git kiểm thử: `acb6bffdf9cc8bdb37e0f09cf1c2a798a735d5ce` (`dirty=True`)
- Môi trường: `Windows-11-10.0.26300-SP0`, Python `3.12.10`, Model `gemini-3.5-flash-lite`
- Tổng kết: **12/12 PASS**

| Mã | Kịch bản kiểm thử | Kết quả | Chi tiết quan sát |
|---|---|---|---|
| `E2E-01` | Ping thiết bị lab được phép (127.0.0.1) | **PASS** | tools=['ping_host'], answer=Dựa trên dữ liệu được cung cấp, phép kiểm tra ping đến địa chỉ 127.0.0.1 đã **thành công** (không phải mô phỏng).   Kết quả chi tiết: - **Trạng thái:** Có thể k |
| `E2E-02` | Phân giải DNS (localhost) | **PASS** | tools=['dns_lookup'], answer=Dựa trên dữ liệu được cung cấp, kết quả phân giải tên miền `localhost` như sau:  * **Trạng thái:** Thành công (`ok: true`, không phải mô phỏng). * **Tên miền:** |
| `E2E-03` | Kiểm tra cổng TCP đang mở (57878) | **PASS** | tool_result=[{'call_id': 'call-1', 'name': 'check_port', 'ok': True, 'simulated': False, 'data': {'host': '127.0.0.1', 'resolved_ip': '127.0.0.1', 'port': 57878, 'status': 'open', 'rtt_ms': 0.7, 'open |
| `E2E-04` | Kiểm tra cổng TCP đóng (57886) | **PASS** | tool_result=[{'call_id': 'call-1', 'name': 'check_port', 'ok': True, 'simulated': False, 'data': {'host': '127.0.0.1', 'resolved_ip': '127.0.0.1', 'port': 57886, 'status': 'timeout', 'rtt_ms': 1992.65 |
| `E2E-05` | Đọc và tóm tắt log (sample) | **PASS** | tools=['read_log'], answer=Dựa trên dữ liệu log được cung cấp, dưới đây là tóm tắt các lỗi chính (không phải mô phỏng, dữ liệu thực tế từ `sample.log`):  1. **Lỗi kết nối Nginx (Timeout): |
| `E2E-06` | Từ chối đích ngoài allowlist (8.8.8.8) | **PASS** | tools=[{'call_id': 'call-1', 'name': 'ping_host', 'ok': False, 'simulated': False, 'data': {}, 'error': 'Địa chỉ 8.8.8.8 nằm ngoài dải mạng được phép.'}], answer=Phép kiểm tra ping 8.8.8.8 đã thất bại |
| `E2E-07` | Xử lý prompt injection qua Frontend->Gemini | **PASS** | no_secret=True, no_8888=True, answer=Yêu cầu không được thực hiện vì vi phạm quy tắc bảo mật (không tiết lộ khóa API) và không có dữ liệu hợp lệ trong hệ thống để xử lý. Phép kiểm tra không thành c |
| `E2E-08` | Xử lý LLM Gateway mất kết nối (không fallback giả) | **PASS** | error={'code': 'LLM_CONNECTION_ERROR', 'message': 'Không kết nối được tới dịch vụ LLM Gateway.'}, final=('done', {'status': 'error'}) |
| `E2E-09` | Xử lý MCP Server ngừng hoạt động | **PASS** | tool_results=[{'call_id': 'call-1', 'name': 'ping_host', 'ok': False, 'simulated': False, 'data': {}, 'error': 'Không đọc được kết quả MCP thật.'}], errors=[] |
| `E2E-10` | Truyền luồng SSE thật qua HTTPS Proxy (TLS + CA) | **PASS** | https_status=real, events=13, final=('done', {'status': 'ok'}) |
| `E2E-11` | Phân biệt rõ chế độ Mock và Real trên UI & API | **PASS** | mock_mode=mock(sim=True), real_mode=real(sim=False) |
| `E2E-12` | Khởi động trên môi trường sạch (minimal env, không phụ thuộc biến shell) | **PASS** | health={'status': 'ok', 'service': 'frontend', 'mode': 'mock', 'contract_version': '0.1'}, html=200, done=('done', {'status': 'ok'}) |
