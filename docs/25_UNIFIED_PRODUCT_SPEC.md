# NetOps Assistant: một sản phẩm, một điểm truy cập

## Mục tiêu

V2 là application gateway duy nhất. Tái sử dụng scheduler/probe/repository, AI Agent,
Gemini Gateway, MCP V1 và MCP monitoring. Lab và các contract V1 vẫn giữ cho học tập,
không xuất hiện trong điều hướng sản phẩm và không cần chuyển sang frontend V1.

| Module | Trách nhiệm | Phụ thuộc |
|---|---|---|
| identity | Tài khoản, password hash, session DB, CSRF, RBAC | PostgreSQL |
| diagnostics | Ping/DNS/TCP/HTTP/HTTPS/TLS cho device được cấp phép | identity, probe/V1 tools |
| intelligence | Chat Agent, Gateway, MCP, context DB và sự cố | identity, diagnostics |
| observability-ui | Topology nguồn xác thực, telemetry, navigation và auto session | identity, diagnostics, intelligence |

Thứ tự: identity → diagnostics → intelligence → observability-ui → E2E/review/deploy/commit.

## Hợp đồng và quyết định

- Login username/password, cookie HttpOnly SameSite=Lax, session 8 giờ trong DB; mật khẩu scrypt.
  Khởi tạo Admin bằng biến môi trường ở backend, không dùng token làm mật khẩu mặc định.
- Session khôi phục khi reload; login tự nạp dashboard. CSRF header bắt buộc cho mutation cookie.
  Bearer API cũ giữ cho automation; không hiển thị token trên sản phẩm.
- Viewer chỉ đọc. Operator chạy kiểm tra/AI/xác nhận. Admin CRUD device và tài khoản.
- POST `/api/v2/auth/login`, `/auth/logout`; GET `/session`; GET/POST `/users` cho Admin.
- POST `/devices/{id}/diagnostics` chọn protocol và cổng/path hợp lệ. Dùng probe hiện tại;
  lưu kết quả chẩn đoán riêng với nguồn/thời gian; không thay đổi cấu hình hoặc trạng thái
  incident bằng phép đo khác protocol của scheduler.
- POST `/api/v2/chat`: question + device_id/incident_id. Context lấy lại ở server;
  frontend không được tự cung cấp bằng chứng/host. Agent gọi planner/Gemini/MCP thật,
  alias ràng buộc với device được cấp phép, không chạy đích do model tự đặt.
- GET `/topology` và `/telemetry`: dữ liệu DB có nguồn và timestamp. Không có discovery
  L2/L3 nên không vẽ liên kết giữa router/switch hoặc thêm CPU/bandwidth giả.
- Một Compose sản phẩm publish một cổng monitor-api; Agent/Gateway/MCP/DB chạy private.
  Lab source, endpoint học tập và tests cũ giữ lại; không gắn menu Lab vào portal.

## Cấu trúc, phong cách và kiểm thử

FastAPI + SQLAlchemy + ES modules, không thêm runtime dependency. Module auth/diagnostics/
product-AI tách khỏi worker. Migration thêm bảng session/diagnostic, không xóa dữ liệu.
DOM dữ liệu không tin cậy qua escape/textContent; secret không vào git/log/context Gemini.

Ví dụ request chuẩn: `request('/chat', {method:'POST', body:JSON.stringify({question, device_id})})`.

Lệnh: `.venv\Scripts\python.exe -m pytest -q`; `node --test tests/test_portal_*.cjs`
(browser test cần env riêng); `docker compose -f compose.product.yaml up --build -d --wait`.

Tiêu chí: login/logout/expiry/CSRF/RBAC; refresh tự đăng nhập; CRUD/check/history/incident;
chat qua Agent→Gateway/MCP với DB thật; tools không vượt device scope; lỗi Gemini không mất
bằng chứng; không mock fallback; topology không có edge giả; telemetry có provenance;
E2E PostgreSQL + trình duyệt responsive/dark và hồi quy Lab hiện có. Ghi rõ phần nào
kiểm thử bằng fixture ở biên mạng, phần nào gọi provider thật.

Luôn kiểm thử trước commit; không merge main; không commit secret hoặc xóa Lab tests.
