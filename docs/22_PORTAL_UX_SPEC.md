# Cổng quản trị NETOPS_ASSISTANT V2

## Mục tiêu và phạm vi

Một giao diện tiếng Việt dùng chung tại frontend `/` và monitoring `/`.
Không thay scheduler, probe, PostgreSQL, migration hay cơ chế mở/phục hồi sự cố.
Chương 7 được giữ tại `/lab/chapter7`, có nhãn Lab và đường về cổng quản trị.

| Module | Trách nhiệm | Phụ thuộc |
|---|---|---|
| portal-shell | Sidebar, responsive, theme, kết nối và vai trò | API session |
| network-views | Tổng quan, thiết bị, lịch sử, báo cáo | portal-shell, API V2 hiện tại |
| incident-workspace | Sự cố, thông báo, bằng chứng và AI streaming | network-views |
| lab-access | Chương 7 và tài liệu thực hành | portal-shell, V1 hiện tại |

Thứ tự: shell → network-views → incident-workspace → lab-access → kiểm thử/review.

## Tiêu chí chấp nhận

- Tám trang sidebar đúng yêu cầu; Lab là mục tách biệt. Tổng quan là trang đầu.
- Chưa kết nối hiển thị hướng dẫn, không hiển thị số 0 giả như dữ liệu đã đo.
- Token chỉ trong bộ nhớ tab; vai trò do backend xác nhận, không cho tự chọn quyền.
- Admin CRUD thiết bị; Operator kiểm tra, xác nhận và AI; Viewer chỉ đọc bằng chứng.
- Dashboard đọc thiết bị, sự cố, thông báo thực từ API; tự làm mới mặc định 30 giây,
  dừng khi tab ẩn, không chồng request. Có lần đồng bộ và cảnh báo dữ liệu cũ.
- Lịch sử lấy checks/metrics của thiết bị chọn, tối đa 500 mẫu, lọc khoảng thời gian;
  biểu đồ dùng trục thời gian thật, không nội suy mẫu vắng thành kết quả thành công.
- Bộ lọc thiết bị, trạng thái thiết bị và trạng thái sự cố có empty state riêng.
- Mỗi sự cố mở bằng chứng/AI theo thiết bị, hiển thị ID/ngày mở để tránh nhầm ngữ cảnh.
- Bằng chứng chia kết quả đo, giả thuyết, dữ liệu thiếu; JSON chỉ trong details tùy chọn.
- Form/dialog thay prompt/confirm/alert; lỗi tiếng Việt, loading, mất kết nối,
  xác thực lỗi, AI không khả dụng và stream gián đoạn đều có thông báo.
- Báo cáo tổng hợp từ dữ liệu đã tải, ghi rõ giới hạn 500 sự cố/thông báo gần nhất;
  xuất CSV có chống formula injection, không hứa SLA hoặc tổng lịch sử toàn hệ thống.
- Theme sáng/tối theo hệ thống và tùy chọn lưu cục bộ; dùng bàn phím được,
  dialog quản lý focus, tooltip đọc được, bố cục ở 320/768/1024/1440px.

## Kiến trúc và hợp đồng

FastAPI + HTML/CSS/JavaScript modules thuần, không thêm dependency runtime.
`services/frontend/portal/` chứa shell và các module giao diện.
`services/frontend/portal_routes.py` phục vụ assets/Lab và proxy tới upstream cố định.
Frontend proxy `/api/v2/*` tới `MONITOR_BASE_URL`; monitoring tiếp tục xử lý V2 trực tiếp.
Monitoring proxy V1 Lab tới `FRONTEND_BASE_URL`. Proxy không nhận URL từ người dùng,
không theo redirect, chỉ chuyển Authorization/Content-Type và giữ streaming.

`GET /api/v2/session` yêu cầu Bearer token, trả `{role, mode}`; không lộ token/cấu hình.
Các API hiện hữu và HTTP status giữ nguyên. Không thêm schema database.

## Quy ước

DOM chứa dữ liệu API dùng `textContent` hoặc HTML escaping tập trung. Các module
tách state/API, view, action và chart; class CSS dùng token semantic.
Ví dụ: `badge(device.status)` trả nhãn tiếng Việt, không chèn dữ liệu thô vào HTML.

## Kiểm chứng

Python: `.venv\Scripts\python.exe -m pytest -q`.
JavaScript Lab: `node --test tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs`.
Portal: unit tests dữ liệu/SSE và E2E trình duyệt với FastAPI/DB kiểm thử riêng.
Kiểm tra CRUD, RBAC, refresh, filter/chart, AI lỗi/cancel, trạng thái trống/lỗi,
navigation, theme, keyboard và responsive. Dữ liệu test chỉ nằm trong fixture/test DB.

## Ranh giới

Luôn giữ backend là nguồn sự thật, không retry mutation tự động, không commit secrets.
Không viết lại monitoring, không seed dữ liệu production, không merge main.
Không sửa schema/dependency/CI ngoài phạm vi. Commit trên `feature/real-monitoring`.
