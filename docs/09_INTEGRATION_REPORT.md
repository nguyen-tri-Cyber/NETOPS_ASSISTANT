# Báo cáo MVP tích hợp — 01/12/2026

Mục tiêu: hoàn thiện demo hiện có theo SRS/checklist leader, giữ lịch sử sinh viên. Không thêm database, đăng nhập, Kubernetes hoặc công cụ thay đổi cấu hình mạng. Đã đọc SRS, Architecture, API Contract, Acceptance và checklist trước chỉnh sửa. Theo xác nhận của người dùng, đề gốc Case Study/Lab sẽ được cung cấp sau; ưu tiên hoàn tất MVP.

## Git và phạm vi kiểm kê

Đã fetch origin và danh sách fork công khai GitHub API. Có một fork công khai: `mytuyen2104/NETOPS_ASSISTANT`, với các nhánh Dkhoa, Kiet, Kimtuyen, dev, dmnh, main, nhom4/agent. Các nhánh origin: main, group-1/frontend, nhom2/llm-gateway, nhom3/mcp-server, nhom4/ai-agent, nhom5/security.

- Main ban đầu: `00b3ed1`.
- Merge `origin/nhom4/ai-agent` → `9491063`: hai commit còn thiếu, bổ sung hướng dẫn và AI_LOG.
- Merge `student-fork/Kiet` → `1c4922e`: giữ commit `8892083` của sinh viên cùng validation/tests. Xung đột add/add tool_handler được giải quyết bằng giữ các helper sinh viên và interface orchestrator đang dùng.
- `git merge-base --is-ancestor <ref> main`: tất cả 14 ref origin/fork liệt kê (kể cả origin/HEAD) là tổ tiên của main sau merge. Không rebase, force push hoặc xóa branch.
- Chỉ xác nhận origin và fork công khai nhìn thấy qua API tại thời điểm kiểm kê; không khẳng định đã kiểm tra fork riêng tư không có quyền truy cập. Thay đổi nằm trên main cục bộ, chưa push GitHub.

## Thay đổi

| Nhóm file | Nội dung |
|---|---|
| `services/agent/main.py`, `llm_client.py`, `mcp_client.py`, `tool_handler.py` | Real orchestration, SDK lifecycle, validate tham số, tối đa 3 calls, timeout, tool failure thành dữ liệu thiếu để model biết; từ chối Gateway mock/tool giả |
| `services/llm_gateway/main.py` | Gemini tool calling với schema lab thật; bỏ candidate target fixture; token cap, SSE usage, lỗi stream rõ ràng; giữ retry hữu hạn và không replay |
| `services/mcp_tools/http_app.py`, `tools.py` | ASGI MCP thật có health; phân biệt TCP open/closed/timeout/unreachable; giữ allowlist, DNS pinning, shell=False và audit của G3 |
| `services/frontend/main.py`, `index.html` | Proxy mode thật, timeout phù hợp; nhãn nguồn SSE; kết quả/AI text được escape |
| `services/frontend/static/js/chat_view.js`, `telemetry.js`, `topology.js` | Ô chưa đo hiển thị thiếu dữ liệu; output thật lấy từ kết quả tool; sơ đồ/biểu đồ mẫu gắn nhãn minh họa; escape HTML |
| `shared/config.py`, `shared/lab_tools.py`, `contracts/lab_tool_schemas.json` | Thêm mode real và schema ba công cụ thật, giữ fixture/read_log tương thích |
| `scripts/run_demo.py`, `scripts/smoke_test.py` | Một lệnh chọn mock/real, kiểm tra cổng/readiness/cleanup, key chỉ truyền cho Gateway; UTF-8 stdout Windows |
| `infra/integration/check_integration.py`, `infra/security_check/scan_secrets.py` | Live T10 không coi simulated là Pass; cho phép .env.example ở thư mục con nhưng vẫn chặn .env thật |
| `requirements.txt`, `requirements-dev.txt`, `.env.example` | Chốt MCP SDK 2.3.0, schema validator và pytest; cấu hình thật minh bạch, không key hardcode |
| `tests/test_agent.py`, `test_modes.py`, `test_frontend_stream.cjs`, `services/mcp_tools/tests/test_tools.py` | Cập nhật fixture/schema, mode mới, UI thật và kết quả TCP đúng theo môi trường |
| `tests/test_real_integration.py`, `test_gateway_provider.py`, `test_mcp_live.py`, `test_port_outcomes.py`, `test_secret_examples.py`, `test_frontend_metrics.cjs` | Regression và tích hợp: tham số sai, provider retry/timeout/usage, không replay, MCP HTTP thật, từ chối scope, XSS, không dựng số đo |
| `README.md`, `docs/02_ARCHITECTURE.md`, `03_API_CONTRACT.md`, `09_INTEGRATION_REPORT.md`, `10_DEMO_GUIDE.md`, `tasks/todo.md` | Hướng dẫn, quyết định tích hợp, danh sách công việc và bằng chứng |
| `docs/AI_LOG.md`, `docs/nhom4_agent_guide.md` | Tài liệu sinh viên được đưa vào bằng merge, giữ tác giả/lịch sử; các hướng dẫn cũ xem cùng guide tích hợp mới |

## Bằng chứng kiểm thử

Môi trường: Windows, Python 3.12.10 trong `.venv`, Node.js 24.15.0, OpenSSL được script G5 tìm thấy. Lệnh chạy từ repository root. Log cục bộ ở `logs/` (gitignored).

| Lệnh / phép thử | Kết quả đã quan sát |
|---|---|
| `python -m pytest tests services/mcp_tools/tests infra/tests -q` | 112 passed, 4 subtests passed; 1 DeprecationWarning từ Starlette/AnyIO |
| `node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs` | 11 passed; UTF-8 chia từng byte, LF/CRLF/CR, thiếu done, nhãn thật, escape output và không có số đo mặc định |
| `python scripts/smoke_test.py` | ALL SMOKE CHECKS PASSED (mock only), đủ bốn service TCP HTTP, outage Gateway tạo error/done:error |
| `python -m infra.integration.check_integration --mode starter-mock` | 7/7 INT checks Pass, nhãn mock; không tính T10 thật |
| Runner `start('real')` với key/model placeholder, chỉ gọi health | Bốn service báo đúng real/real/gemini/real, MCP /mock/rpc trả 404; đã dừng sạch. Không gửi lời gọi Gemini |
| `tests/test_mcp_live.py` | SDK initialize/list/call HTTP thật; ping 127.0.0.1 reachable, DNS localhost có địa chỉ, TCP cổng test mở; scope 203.0.113.1 bị chặn trước probe |
| Tích hợp trong `test_mcp_live.py` | Frontend → Agent → Gateway bằng ASGI + MCP HTTP thật. Chỉ provider Gemini giả; xác nhận tool result open=true/simulated=false đi vào prompt answer, SSE usage/done đúng |
| `tests/test_gateway_provider.py` | HTTP mock 429/503/timeout dừng ở 3 lần; partial stream không replay; token cap 4096; usage provider chuyển đúng SSE. Không gọi API trả phí |
| TLS suite `infra/tests/test_security_and_tls.py` | Plaintext và TLS hợp lệ hoạt động; CA không tin cậy, hostname sai, cert hết hạn đều bị từ chối. Client CERT_REQUIRED/check_hostname, tối thiểu TLS 1.2 |
| `python -m infra.security_check.scan_secrets` | Pass: không phát hiện mẫu key/private key/TLS bypass hoặc file bí mật tracked. Đây là giới hạn của bộ quét, không phải audit toàn lịch sử Git |
| `python -m pip check`, `git diff --check` | Không có dependency conflict hoặc lỗi whitespace |

Regression ban đầu: ba test mới fail trên hành vi cũ (Agent chưa validate, plan dùng target fixture, stream lỗi không có error). Sau sửa đều pass. Lỗi sẵn có secret scanner gắn nhầm `.env.example` con được sửa kèm test. Smoke trên Windows ban đầu lỗi encode stdout cp1258; đã chuyển UTF-8 và chạy lại thành công. TCP loopback đóng có thể timeout trên Windows; kiểm thử không gán nhầm thành refused, các nhánh lỗi được xác minh riêng bằng fault injection.

## Ma trận Acceptance

| ID | Trạng thái MVP / phần còn thiếu |
|---|---|
| T01 | Mock khởi động/health/smoke đạt; runner real khởi động/health đúng mode với placeholder. Chưa gọi Gemini bằng credential thật |
| T02–T03 | HTTP/ASGI và JS handler tests đạt; chưa ghi bằng chứng thao tác trình duyệt thủ công |
| T04 | Adapter/tool calling/streaming có code và test provider giả; **chưa kiểm chứng Gemini thật** |
| T05 | Đạt kiểm thử provider giả: finite retry/timeout/no replay |
| T06 | MCP SDK + Streamable HTTP thật đạt; **Inspector chưa chạy**, chưa đủ toàn tiêu chí |
| T07 | Ba công cụ thật đạt trên loopback. Chưa kiểm tra thiết bị lab ngoài máy này |
| T08 | Tham số/scope/injection/DNS regression tests đạt |
| T09 | Timeout TCP và provider lỗi đạt qua fault injection, UI error/stream tests đạt; chưa ghi demo gián đoạn thủ công |
| T10 | Tích hợp MCP thật + provider giả đạt; **chưa có Gemini thật nên chưa nghiệm thu T10** |
| T11 | TLS client/server tự động đạt; **chưa có Wireshark/pcap đối chiếu**, chưa đủ toàn tiêu chí |
| T12 | Cert không tin cậy/sai hostname/hết hạn bị từ chối trong test thật |
| T13 | Secret scan Pass trong phạm vi bộ quét; không tuyên bố đã audit toàn bộ ảnh/log/lịch sử |
| T14 | Có hướng dẫn/tài liệu/AI_LOG; demo và vấn đáp sinh viên chưa thực hiện |

## Case Study và Lab 7.1, 7.2, 7.3

Tại lượt triển khai MVP chưa có đề gốc. Người dùng sau đó cung cấp [nội dung Chương 7](CHUONG_7_LAP_TRINH_MANG.md). Bảng đối chiếu chính xác và phần còn thiếu được cập nhật riêng tại [11_CHAPTER7_REQUIREMENTS.md](11_CHAPTER7_REQUIREMENTS.md).

- Lab 7.1: API LLM, console, SSE, số đo thời gian/token/chi phí, server giả lập retry.
- Lab 7.2: MCP network tools, Inspector, cả stdio và Streamable HTTP, JSON-RPC/headers và kiểm tra scope/injection.
- Lab 7.3: TLS chat, CA/SAN, Wireshark, phân tích gợi ý AI sửa cert và quét lịch sử Git.
- Case Study còn yêu cầu read_log thật, risk table OWASP, ít nhất 5 kịch bản prompt injection trực tiếp/gián tiếp, TLS client–backend và Docker.

Kết quả kiểm thử MVP phía trên vẫn là bằng chứng cho phạm vi đã chạy; **không đủ để tuyên bố hoàn thành toàn bộ đề gốc**. Checklist leader rút gọn không thay thế các tiêu chí bổ sung này.

## Việc còn lại để nghiệm thu thật

1. Cấp key/model trong môi trường Gateway, chạy `--mode real`, lưu luồng UI/Gemini/MCP thật theo `10_DEMO_GUIDE.md`.
2. Inspector list/call cả ba công cụ và lưu minh chứng; kiểm tra trên đích lab được giảng viên cho phép nếu yêu cầu.
3. Bắt pcap plaintext/TLS theo hướng dẫn G5, không ghi secret vào bằng chứng.
4. Đề gốc đã nhận; thực hiện phần còn thiếu theo `11_CHAPTER7_REQUIREMENTS.md` và demo/vấn đáp. Theo đề gốc, HTTPS WebApp/Docker là yêu cầu Case Study; chúng không thay thế bài TLS socket riêng. Compose hiện giữ chế độ mock và chưa kiểm thử Docker.

## Nhật ký AI và quyết định kỹ thuật

AI hỗ trợ kiểm kê Git, đọc tài liệu, ghép code sinh viên, thêm adapter/schema, viết test và tài liệu. Mọi kết quả ở trên lấy từ lệnh đã chạy; không dùng câu trả lời AI làm bằng chứng phép đo. Giữ fixture để các nhóm phát triển độc lập, thêm schema lab riêng để không làm mất ví dụ cũ. Dùng cùng MCP SDK 2.3.0 với G3 để tránh sửa lại server. Giữ HTTP nội bộ loopback và TLS demo riêng đúng phạm vi, không thêm hạ tầng thương mại.

Đối chiếu giao thức với [tài liệu Gemini OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai) và [Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk); API SDK được xác nhận thêm bằng signature/source gói 2.3.0 đã cài. Những nguồn này xác nhận cách tích hợp, không xác nhận lời gọi Gemini đã thành công.
