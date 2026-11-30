# MINH CHỨNG KẾT QUẢ THỰC HIỆN – NHÓM 1 (FRONTEND)

## 1. Trạng thái các mục trong Checklist bàn giao

| Mục kiểm tra | Trạng thái | Minh chứng |
|---|---|---|
| Tiếp nhận bộ khung dự án và tạo nhánh Git | **ĐẠT** | Nhánh: `group-1/frontend` tách từ `main` |
| Tìm hiểu cách Frontend giao tiếp Backend | **ĐẠT** | Đã viết tài liệu [KNOWLEDGE.md](KNOWLEDGE.md) |
| Nhập câu hỏi và hiển thị câu trả lời AI | **ĐẠT** | Textarea 2000 ký tự, gợi ý mẫu, phím tắt Ctrl+Enter |
| Phản hồi theo luồng Streaming (SSE) | **ĐẠT** | Đọc sự kiện `delta`, nối mượt mà thời gian thực |
| Hiển thị kết quả kiểm tra mạng trực quan | **ĐẠT** | Thẻ trực quan hóa Ping, DNS Lookup, Check Port, Read Log |
| Trạng thái đang xử lý và thông báo lỗi | **ĐẠT** | Trạng thái realtime, nút Hủy (Abort), bắt HTTP 422 & ngắt luồng |
| Kiểm thử bằng Mock API độc lập | **ĐẠT** | Chạy độc lập hoàn hảo với chế độ Mock mặc định |
| Kiểm thử tự động (Unit Test & Node Test) | **ĐẠT** | 10/10 Python tests PASS, 8/8 JS stream tests PASS |

---

## 2. Nhật ký chạy kiểm thử thực tế

### A. Kiểm thử Python Unit Test (`python -m unittest discover -s tests -p "test_*.py" -v`)
```text
test_agent_mock (test_fixtures.StandaloneTests) ... ok
test_frontend_mock (test_fixtures.StandaloneTests) ... ok
test_gateway_mock (test_fixtures.StandaloneTests) ... ok
test_scope (test_fixtures.StandaloneTests) ... ok
test_tools_mock (test_fixtures.StandaloneTests) ... ok
test_chat_invalid_schema_rejected (test_frontend.FrontendServiceTests) ... ok
test_chat_mock_streaming_valid (test_frontend.FrontendServiceTests) ... ok
test_health_endpoint (test_frontend.FrontendServiceTests) ... ok
test_index_html_served (test_frontend.FrontendServiceTests) ... ok
test_unsupported_modes_fail_at_import (test_modes.ModeConfigurationTests) ... ok

----------------------------------------------------------------------
Ran 10 tests in 4.956s

OK
```

### B. Kiểm thử JavaScript Node Test (`node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs`)
```text
✔ handles full event lifecycle: meta -> tool_start -> tool_result -> delta -> usage -> done (3.956ms)
✔ handles Vietnamese multibyte UTF-8 stream split at every single byte boundary (8.6587ms)
✔ handles error event and sets state message (1.2031ms)
✔ renders UTF-8 SSE with LF, including byte boundaries (5.3637ms)
✔ renders UTF-8 SSE with CRLF, including byte boundaries (4.7117ms)
✔ renders UTF-8 SSE with CR, including byte boundaries (1.6568ms)
✔ reports a stream that ends without done (1.1178ms)
✔ renders tool output as text and handles multiline data (0.9185ms)
ℹ tests 8
ℹ suites 0
ℹ pass 8
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 128.4891
```

---

## 3. Xác minh giao tiếp mạng trên cổng chạy thực tế

- **Health check (`GET /health`):**
```json
{
  "status": "ok",
  "service": "frontend",
  "mode": "mock",
  "contract_version": "0.1"
}
```

- **Mô phỏng trả về các sự kiện SSE khi gọi `POST /api/v1/chat`:**
```text
event: meta
data: {"request_id":"c6da9f87-3475-4bb6-b8c1-1554d193d5f1","simulated":true,"contract_version":"0.1"}

event: tool_start
data: {"call_id":"call-1","name":"ping_host","arguments":{"host":"lms.demo.local"}}

event: tool_result
data: {"call_id":"call-1","name":"ping_host","ok":true,"simulated":true,"data":{"host":"lms.demo.local","reachable":true,"rtt_ms":12},"error":null}

event: delta
data: {"text":"[MÔ PHỎNG]"}

event: done
data: {"status":"ok"}
```
Dữ liệu hiển thị trực tiếp lên giao diện người dùng chính xác, không trễ, không mất gói.
