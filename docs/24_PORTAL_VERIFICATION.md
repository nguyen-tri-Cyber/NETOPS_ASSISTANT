# Kiểm chứng UI/UX cổng quản trị · 01/12/2026

## Phạm vi và môi trường

Nhánh `feature/real-monitoring`. FastAPI hiện có, Chrome headless, Node 24,
PostgreSQL 17 trong container kiểm thử riêng `netops-portal-ui-pg` (database `portal_ui_test`).
Không sử dụng/sửa dữ liệu các stack monitoring có sẵn. Không seed dữ liệu vào sản phẩm.
Thiết bị, lịch sử, sự cố, audit trong E2E được tạo qua API thật, dùng phép đo HTTP/TCP loopback.
Không thay scheduler, probe, cơ chế sự cố, schema hoặc migration.

## Kết quả

| Kiểm tra | Kết quả |
|---|---|
| Toàn bộ Python suite | 167 passed, 4 subtests passed; 3 deprecation warnings đã có từ thư viện/startup |
| JavaScript Lab + core portal | 16 passed |
| E2E browser portal + frontend proxy/Lab | 2 passed |
| Axe WCAG 2 A/AA và 2.1 AA | Không phát hiện vi phạm trên 8 trang × 2 theme |
| Responsive | 320 / 768 / 1024 / 1440px, không tràn ngang trang; bảng cuộn trong khung |
| Console/runtime/native dialogs | Không có lỗi JS hoặc prompt/alert/confirm trong luồng portal |
| Docker image | Build thành công; 18 lượt kiểm tra portal/assets/Lab + session RBAC trong container không có mạng |
| Compose hợp nhất | Frontend proxy đúng `monitor-api:8010`; Monitoring proxy Lab đúng `frontend:3000` |

Các luồng được xác minh: token sai/đúng; onboarding; thêm/sửa/xóa thiết bị qua dialog;
phép đo HTTP 200 thực và lịch sử; ba TCP failures thực mở sự cố, hai HTTP successes thực phục hồi; xác nhận và lọc sự cố;
phân tích theo sự cố; Viewer/Operator/Admin; báo cáo CSV UTF-8; nhật ký Admin;
theme; polling định kỳ; backend mất kết nối giữ dữ liệu cũ và khôi phục;
lỗi history/evidence và retry; ngăn focus thoát dialog; mobile menu;
cổng frontend proxy V2 và V1 Lab streaming.

## Bằng chứng và tái chạy

Ảnh chụp, CSV và JSON axe tại `logs/portal-browser/` (gitignored): onboarding,
dashboard sáng/tối, bằng chứng AI, bốn kích thước màn hình, Lab, kết quả E2E.
Test code được commit trong `tests/test_portal.py`, `test_portal_core.cjs`,
`test_portal_browser.cjs`, `portal_browser_server.py`.

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/test_portal_core.cjs tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs
```

Browser E2E cần Playwright và `@axe-core/playwright` cài riêng trong thư mục tạm,
không thêm runtime dependency vào sản phẩm. Chạy hai terminal server và một terminal test.
Database phải là database kiểm thử rỗng tên `portal_ui_test`; server từ chối tên khác.
Không chạy server kiểm thử trên cổng public; chỉ loopback, token test cố định.

```powershell
# Terminal 1: có thể bỏ biến URL để dùng SQLite in-memory cho quick check
$env:PORTAL_TEST_DATABASE_URL='postgresql+psycopg://<test-user>:<test-password>@127.0.0.1:<test-port>/portal_ui_test'
.venv\Scripts\python.exe -m uvicorn tests.portal_browser_server:app --host 127.0.0.1 --port 18120

# Terminal 2
$env:MONITOR_BASE_URL='http://127.0.0.1:18120'
$env:FRONTEND_MODE='mock'
.venv\Scripts\python.exe -m uvicorn services.frontend.main:app --host 127.0.0.1 --port 18121

# Terminal 3: công cụ kiểm thử cài ngoài repo
npm.cmd install --prefix "$env:TEMP/netops-portal-browser" --no-save --no-package-lock playwright @axe-core/playwright
$env:PORTAL_BROWSER_NODE_MODULES="$env:TEMP/netops-portal-browser/node_modules"
node --test tests/test_portal_browser.cjs
```

Hai browser tests chạy tuần tự và chỉ xóa các thiết bị trong database kiểm thử chuyên dụng.
Dừng server và xóa container kiểm thử sau khi chạy; không xóa volume monitoring đang dùng.

## Giới hạn kiểm chứng

Gemini thật và Telegram thật không được gọi trong lần kiểm thử UI này. Gateway vắng mặt
được kiểm thử thật; thành công/gián đoạn/hủy SSE dùng fixture ở biên mạng trong browser test,
không nằm trong mã sản phẩm. Luồng Gemini/Telegram hiện có không bị viết lại.
Axe không thay thế kiểm thử toàn diện với screen reader hoặc người dùng thực tế.
Các báo cáo/phép đếm sự cố tuân theo giới hạn 500 bản ghi của API hiện tại.

## Quyết định kiến trúc và review

Một bộ HTML/CSS/ES modules dùng chung cho hai service; V1 chỉ ở Lab.
Proxy upstream cố định, không redirect và không chuyển cookie. Session endpoint tái sử dụng
RBAC backend, không đưa secret vào HTML/storage/log. Không thêm dependency runtime.
Thay trang monitoring cũ bằng portal chung để tránh hai nơi bảo trì và browser prompt/confirm.
Review correctness/security/performance/accessibility: focus dialog được khóa, sidebar ẩn có inert,
request cũ không ghi đè phiên mới, SSE giữ UTF-8/CRLF, dữ liệu API được escape,
CSV vô hiệu hóa công thức, polling giới hạn và mutation không tự retry.

## Hồi quy kết nối sau triển khai

Phát hiện frontend mới đang gọi các container Monitoring API cũ thiếu `/api/v2/session`.
HTTP 404 bị dùng chung thông báo thiết bị đã bị xóa. Đã bổ sung kiểm thử
`tests/test_portal_request.cjs`: 404 ở bước session giải thích lệch phiên bản/proxy;
404 khi truy cập thiết bị vẫn giữ thông báo không tìm thấy dữ liệu.

Đã build/cập nhật riêng API của hai project đang chạy, giữ nguyên database URL và token.
Trình duyệt xác minh đăng nhập Admin thành công ở `3000`, `8010` và `18010`, tải dữ liệu
không lỗi và không có lỗi JavaScript. Token từng project chỉ được dùng trong bộ nhớ,
không ghi vào bằng chứng. Bằng chứng chỉ chứa port, vai trò, mode và kết quả.
Kiểm thử hồi quy: 7 API tests và 5 JS tests (core + request) passed.
