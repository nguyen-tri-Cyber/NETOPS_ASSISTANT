# Báo cáo kiểm thử V2 — 01/12/2026

> **Cập nhật Phase 5 sau lần chạy Docker lab:** Kết quả mới bên dưới thay thế các mục “chưa kiểm chứng” ở phần ghi nhận ban đầu của tài liệu này. Không coi các kết quả lab là chứng nhận production-ready.

| Phép kiểm tra mới | Kết quả quan sát |
|---|---|
| Docker Compose lab cô lập | 10 container healthy gồm monitor-db/API/worker/notify/MCP, lab-web/DNS/host/TLS/DB; project `netops-v2-labtest`, subnet riêng 172.30.54.0/24 và 172.30.55.0/24, API chỉ bind 127.0.0.1:18010 |
| RBAC | Viewer đọc được nhưng không tạo/check device; Operator check được nhưng không tạo device hay đọc audit; Admin tạo và đọc audit; thiếu bearer trả 401 |
| Allowlist | TCP đến 8.8.8.8:53 trả 403, không tạo check result |
| HTTP 503 / incident / phục hồi | 3 HEAD thật trả 503, tạo đúng 1 incident; 2 HEAD 200 đóng incident |
| DNS | UDP query thật tới lab-dns trả NXDOMAIN (`DNS_RCODE_3`), sau đó trả thành công |
| TLS | Certificate `expired_server.crt` được OpenSSL xác nhận `certificate has expired` với hostname `lab-tls`; V2 trả `TLS_CERT_INVALID`; cert hợp lệ được chấp nhận sau khi đổi profile |
| Packet loss | `tc netem loss 50%` trong riêng lab-host với NET_ADMIN: 2/20 TCP probe thất bại, 18 thành công; bỏ qdisc thì probe thành công. Mẫu này chứng minh fault hoạt động, không ước lượng chính xác loss rate dài hạn |
| Dừng/phục hồi web | `stop lab-web` làm check thất bại; `start` làm check thành công |
| LLM mất kết nối | Gateway vắng mặt: worker tự ghi 2 check trên device mới, `/diagnose` trả `LLM_UNAVAILABLE` không fallback mock |
| Persistence | Check/metrics/incident/audit đọc được từ PostgreSQL; restart API container vẫn đọc lại check cũ |
| Rate limit | Viewer nhận HTTP 429 trong 121 request liên tiếp |
| Gemini V2 thật | Sau khi sửa payload vượt 2.000 ký tự, SSE trả `evidence`, 24 `delta`, `usage`, `done` và không có `error`; Gateway ghi `simulated=false`, 680 input / 548 output tokens. Không in nội dung AI hay key trong báo cáo |
| Python / JavaScript | `160 passed, 4 subtests passed, 3 warnings`; Node `12 passed` |
| Integration Chương 7 | `starter-mock` INT-01..INT-07 đều Pass; `simulated=True`, không ghi là kiểm chứng live |
| Security scan | `scan_secrets --scan-history`: PASS, 36 commits / 20 refs, không phát hiện key hardcode, private key tracked, frontend key leak hay TLS bypass |
| Compose / whitespace | `docker compose ... config --quiet` và `git diff --check` thoát 0 |

Các kiểm tra Phase 5 dùng `.venv\Scripts\python.exe labs/v2_lab/verify_e2e.py`, `verify_evidence.py`, `verify_gemini.py` trên project labtest. Lần chạy đầu phát hiện lỗi phân loại TLS (`SSLCertVerificationError` bị bắt như `ValueError`); đã thêm test hồi quy và sửa. Lần gọi Gemini đầu trả 422 vì câu hỏi dài hơn API Contract; đã giới hạn evidence xuống 3 check, 2 incident và thêm test. Các kết quả thành công ở bảng là sau khi sửa/rebuild.

**Chưa kiểm chứng:** Telegram gửi tới người nhận thật vì không có `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID`; integration Case Study 12 ca với Gemini chưa chạy lại trong lượt này; nhiều worker cạnh tranh trên PostgreSQL, VPS/VPN và tải dài hạn chưa kiểm chứng. Lab cert/key và credential thử nghiệm nằm ngoài Git. Bộ kiểm thử không chứng minh độ ổn định trên môi trường vận hành thực tế.

Nhánh: `feature/real-monitoring`, base lúc tạo: `origin/PM_Tri` commit `64d7078`. Không merge `main`, không force push hoặc xóa branch sinh viên.

Các Phase 1–4 đã có commit riêng (`733ca8b`, `f08831f`, `521fa98`, `e169d53`). Thay đổi Phase 5 hiện còn trong working tree, **chưa có commit**, vì thao tác ghi Git cần auto-review và lần duyệt gần nhất bị từ chối do hạn mức; không tuyên bố đã bàn giao Phase 5 hoàn chỉnh.

## Đã chạy và quan sát

| Kiểm tra | Kết quả quan sát |
|---|---|
| `pytest tests services/mcp_tools/tests infra/tests -q -p no:cacheprovider` | **155 passed, 4 subtests passed, 3 warnings** trước test bổ sung `MONITOR_MODE`; bao gồm unit/integration V2 và regression Chương 7 |
| `node --test` ba file frontend | **12 passed, 0 failed** |
| PostgreSQL Docker Phase 1 | `POST /api/v2/devices` tạo device; TCP check thật tới API container `ok=True`, latency `4.94 ms`, lịch sử 1 dòng |
| Restart API container | Device và check vẫn đọc được từ PostgreSQL volume: `checks=1, first_ok=True` |
| Worker Docker độc lập | Device `worker-to-api` tự có check `ok=True` sau 4 giây, dashboard HTTP 200 |
| Incident PostgreSQL | 3 check TCP tới port đóng tạo đúng 1 incident, `failure_count=3` |
| Incident local test | 2 lỗi chưa mở, lỗi thứ 3 mở; bật TCP listener rồi 2 check thành công đóng incident; acknowledge ghi actor |
| Telegram | HTTP mock transport trả 200 dẫn tới status `sent` một lần; 503 giữ status `failed`, không đánh dấu đã gửi. **Chưa gửi Telegram thật.** |
| MCP V2 | MCP SDK gọi Streamable HTTP giữa container, liệt kê đúng 5 tools, `list_devices` trả 3 device; test từ chối device chưa authorized và thiếu MCP token |
| AI khi Gateway không sẵn | PostgreSQL có 9 check cho device; evidence có 2 confirmed mục, không lộ `monitor-api`; SSE trả `LLM_UNAVAILABLE`, không fallback giả |
| DNS UDP lab unit test | Query thật tới local UDP server: success → NXDOMAIN (`DNS_RCODE_3`) → success; fault injection bị từ chối khi không có `LAB_MODE=1` |
| Compose overlay | `docker compose -f compose.monitoring.yaml -f compose.lab.yaml config --quiet` thoát 0; không chứng minh container lab đã chạy |
| Cú pháp và secret | `compileall` thoát 0; Dashboard inline JS parse thành công; secret scan cả working tree + 36 commits/20 refs: 0 finding |
| Test V2 sau cùng | `tests/test_monitoring_v2.py`: **14 passed**, 3 deprecation warnings sau test `MONITOR_MODE`; `git diff --check`: không có lỗi whitespace tại thời điểm kiểm tra |

## Chưa kiểm chứng / bị chặn

Build image lab dùng `python:3.13-slim` từ Docker Hub gặp TLS handshake timeout. Lần thử build từ image local sau đó bị hệ thống auto-review từ chối do hết hạn mức duyệt; lệnh không chạy. Vì vậy không khẳng định đã chạy Docker lab overlay hoặc các fault scenario trong container. Không có credential Gemini/Telegram thật trong phiên; không khẳng định AI live hay alert đã đến người nhận. Chưa kiểm chứng TLS expired, packet loss ở tầng mạng, nhiều worker cạnh tranh trên PostgreSQL, hay VPS/VPN/TLS proxy V2.

Warnings pytest là `anyio`/FastAPI deprecation, chưa gây fail; cần chuyển `@app.on_event` sang lifespan trước khi nâng phiên bản framework. Xem [giới hạn](20_V2_LIMITATIONS.md) và [hướng dẫn chạy](19_DEPLOYMENT_V2.md).
