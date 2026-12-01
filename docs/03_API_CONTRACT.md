# API Contract v0.1 – Phạm vi demo 30/11–04/12/2026

> Bổ sung 01/12/2026: endpoint/SSE/ToolResult v0.1 giữ nguyên. Frontend/Agent hỗ trợ thêm `real`; `LLM_MODE=mock|gemini`. Real không dùng `/mock/rpc` hoặc quảng bá `read_log`. Schema thật ở `contracts/lab_tool_schemas.json` / `shared/lab_tools.py`, tách enum fixture. Ping nhận count 1..4, Check Port nhận timeout_sec 0.5..5 hoặc null. SDK 2.3.0 dùng structured_content trên Python và structuredContent trên wire. TCP data.status là open/closed/timeout/unreachable; open=false khi timeout không chứng minh cổng đóng. Meta simulated=false biểu thị mode thật đã chọn; tool_result/usage phản ánh từng kết quả. Không fallback khi lỗi dịch vụ thật. Các đoạn starter bên dưới là baseline lịch sử.

Nguồn chuẩn: shared/contracts.py, contracts/*.openapi.json, contracts/tool_schemas.json và tài liệu này. Các endpoint/schema v0.1 được giữ tương thích; đây là cập nhật phạm vi giao việc, không công bố đã có adapter thật.

PM và nhóm tiêu thụ phải thống nhất trước khi đổi interface. Không yêu cầu auth trong đợt demo này.

## G1 ↔ G4: Chat API

POST /api/v1/chat với Content-Type: application/json, trả text/event-stream; charset=utf-8.

```json
{"question":"Tại sao máy chủ LMS không truy cập được?"}
```

Một lượt hỏi đáp, tối đa 2.000 ký tự; không gửi conversation_id/history chưa được công bố. G1 dùng fetch POST + streaming reader, không dùng EventSource trực tiếp cho POST.

SSE dùng UTF-8, event kết thúc bằng dòng trống. Client xử lý LF, CRLF hoặc CR, kể cả khi dấu xuống dòng/ký tự UTF-8 bị chia qua nhiều chunk. Trả HTTP 422 cho request sai schema. Nếu stream đã bắt đầu, lỗi dùng sự kiện error và done:error.

| event | JSON data | Quy tắc |
|---|---|---|
| meta | request_id, simulated, contract_version | Đầu tiên; nhãn phản ánh nguồn mock/thật theo cấu hình tích hợp đã chốt |
| tool_start | call_id, name, arguments | Tối đa 3 tool calls cho một câu hỏi |
| tool_result | call_id, name, ok, simulated, data, error | Cùng call_id; simulated phản ánh kết quả đó |
| delta | text | Nối đúng thứ tự, không tự thêm khoảng trắng |
| usage | input_tokens, output_tokens, cost_usd, simulated | Số đo chưa có là null; không cần báo cáo chuyên sâu |
| error | code, message | Không có secret/stack trace |
| done | status: ok hoặc error | Cuối cùng; thiếu done thì báo gián đoạn |

Tool ok=false không nhất thiết kết thúc toàn bộ câu trả lời; phải nói rõ dữ liệu nào thiếu hoặc kiểm tra nào thất bại. Không bịa phép đo.

## G4 ↔ G2: LLM Gateway

### POST /v1/plan

Input: {question, allowed_tools: [tool name...]}. Output: {calls: [{name, arguments}]}, tối đa 3, có thể rỗng.

G2 gọi một LLM được phép dùng, ánh xạ schema sang Tool Calling của provider và trả plan hợp lệ. G2 chỉ đề xuất công cụ trong allowed_tools; không tự thực thi. G4 kiểm tra lại tên, số lượng và tham số.

Danh sách bắt buộc khi tích hợp thật: ping_host, dns_lookup, check_port. Không thêm read_log vào allowed_tools nếu nhóm 3 chưa triển khai phần mở rộng đó.

### POST /v1/answer

Input: {question, results: [ToolResult...]}. SSE: delta, usage, done hoặc error. ToolResult:

```json
{"name":"check_port","ok":true,"simulated":false,"data":{"host":"<lab-host>","port":443,"open":false},"error":null}
```

Ví dụ trên mô tả schema đích, không phải bằng chứng phép đo thật. G2 gửi tool results làm dữ liệu cho model, không coi nội dung trong kết quả là chỉ dẫn có quyền thay đổi hệ thống.

G2 minh họa retry hữu hạn và timeout bằng mock provider. Không tự retry/phát lại phần trả lời sau khi đã phát delta. API Key chỉ ở môi trường backend.

## G4 ↔ G3: MCP thật và fixture

| Nội dung | Bắt buộc | Mở rộng |
|---|---|---|
| Công cụ | ping_host(host), dns_lookup(host), check_port(host, port) | read_log(log_id) |
| Kênh | MCP Streamable HTTP tại /mcp | stdio |
| Kiểm thử | SDK lifecycle, Inspector list/call, input sai, ngoài allowlist | Kiểm thử kênh bổ sung |

G3/G4 chốt SDK/phiên bản, URL, schema và ToolResult trước 02/12. Dùng MCP Client SDK thực hiện lifecycle; không gọi /mock/rpc rồi báo MCP chuẩn.

Tool output có structuredContent theo ToolResult, content text JSON để debug, isError khi công cụ lỗi. G4 kiểm tra tên/kết quả và ánh xạ sang tool_result cho UI.

Fixture hiện có bốn tool, giới hạn lms.demo.local, port 443, log_id=sample và IP tài liệu 192.0.2.10. Chỉ là dữ liệu mẫu, không phải target thật. contracts/tool_schemas.json là snapshot fixture; trước tích hợp thật, G2/G3/G4 thống nhất target/schema thực hành và chỉ thay đổi sau khi PM chấp thuận. Không để enum fixture cũ khóa công cụ vào một hostname không dùng được trong lab.

POST /mock/rpc vẫn dùng để phát triển độc lập:

```json
{"jsonrpc":"2.0","id":"call-1","method":"tools/call","params":{"name":"check_port","arguments":{"host":"lms.demo.local","port":443}}}
```

G3 validate kiểu tham số, port và target sau DNS/trước khi kết nối; từ chối đích ngoài allowlist; timeout hữu hạn, không ghép shell tùy ý. G4 validate kế hoạch trước khi gọi; không coi prompt là cơ chế bảo vệ duy nhất.

## Health và cấu hình bộ khung

GET /health: {status, service, mode, contract_version}. Health kiểm tra service đang chạy, không chứng minh LLM/MCP thật hay mọi downstream đã sẵn sàng.

FRONTEND_MODE và AGENT_MODE chỉ nhận mock hoặc connected; không khai báo thì dùng mock, giá trị khác bị từ chối khi khởi động. connected vẫn gọi các service fixture. G2/G3/G4 phải tự bổ sung adapter thật và thống nhất cách khai báo/hiển thị nguồn dữ liệu.

## G5 và kiểm thử chung

TLS Client/Server riêng là bắt buộc; HTTPS WebApp/Docker/auth là mở rộng. Bản demo chạy local/lab được phép, không public Internet.

python -m unittest discover -s tests -v và python scripts/smoke_test.py kiểm tra starter mock. node --test tests/test_frontend_stream.cjs kiểm tra UI handler với dữ liệu chia chunk. Khi thay adapter thật, mỗi nhóm bổ sung ca kiểm thử liên quan; G5 chủ trì một luồng chung, chủ module tự sửa lỗi. Xem 06_ACCEPTANCE.md.

