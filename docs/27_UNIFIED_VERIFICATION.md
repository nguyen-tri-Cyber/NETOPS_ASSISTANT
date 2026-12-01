# Báo cáo hợp nhất và E2E

Nhánh: `feature/real-monitoring`. Không merge main.

## Bằng chứng đã chạy

- Toàn bộ Python suite, gồm Lab và V1: 181 passed + 4 subtests.
- Kiểm thử auth bổ sung: đăng nhập không cần API token, rate limit cookie, xoay session,
  expiry, hash mật khẩu, chống login CSRF và không reset mật khẩu khi đổi bootstrap env.
- Migration từ schema cũ giữ nguyên thiết bị và lịch sử; bổ sung hai bảng bằng chứng/session.
- 17 kiểm thử JavaScript thuần: parser SSE UTF-8, filter, CSV, thông báo lỗi và hồi quy V1.
- Hai bộ browser E2E cũ được chuyển sang login/session, vẫn giữ CRUD/check/incident/
  history/filter/CSV/RBAC/theme/polling/lỗi/keyboard và kiểm chứng V1 Lab riêng.
- Browser E2E mới cho cả 5 loại công cụ, kết quả lưu thật, Topology, Telemetry và form cấp tài khoản.
- Stack Docker `netops-product-e2e` có PostgreSQL 17, Agent, Gemini Gateway, MCP V1,
  Monitoring MCP và các đích HTTP/DNS/TCP/ICMP/TLS thật. Chỉ publish cổng 18130.
- `scripts/verify_product_e2e.py`: cả 5 probe và diagnostic thành công; 3 TCP failures mở
  sự cố, AI lấy đúng sự cố từ DB; stream hoàn tất có usage thật, nguồn `postgresql`,
  `monitoring.mcp`, `mcp.v1` và công cụ `check_port`, không có lỗi hay mock fallback.
- `tests/test_product_browser.cjs`: browser đăng nhập và tự khôi phục sau reload,
  chạy chat thật qua Agent/Gemini/MCP, hiển thị công cụ/nguồn/usage, không request cổng 3000,
  không lỗi JavaScript, không vi phạm axe WCAG A/AA trên login và trang AI có dữ liệu thật.
- Tổng cộng 4 ca E2E browser đạt; bộ portal kiểm tra 8 trang × 2 theme, responsive và keyboard.

## Tái chạy

```powershell
.venv\Scripts\python.exe -m pytest -q
node --test tests/test_portal_core.cjs tests/test_portal_request.cjs tests/test_frontend_stream.cjs tests/test_frontend_extended.cjs tests/test_frontend_metrics.cjs

# Browser fixture server/PG riêng theo docs/24_PORTAL_VERIFICATION.md
$env:PORTAL_BROWSER_NODE_MODULES="$env:TEMP/netops-portal-browser/node_modules"
node --test tests/test_portal_browser.cjs

# Stack sản phẩm E2E riêng; .env.product-test.local là file test gitignored,
# đặt cổng 18130, subnet/volume/project riêng, admin / product-e2e-password.
docker compose --env-file .env --env-file .env.product-test.local -p netops-product-e2e -f compose.product.yaml -f compose.lab.yaml -f compose.product-lab.yaml up --build -d --wait
.venv\Scripts\python.exe scripts/verify_product_e2e.py
node --test tests/test_product_browser.cjs
```

Không chạy script E2E trên database đang dùng. Script giới hạn cổng 18130 và chỉ tạo/xóa
device `product-e2e-*`. Fixture browser dùng database riêng `portal_ui_test`.
Test Gemini thật dùng key cấu hình sẵn ở backend, không log key/token/mật khẩu.

## Artifact

`logs/product-e2e.json`, `logs/product-browser.json`, `logs/product-ai-real.png` và
`logs/portal-browser/` chứa kết quả/screenshot/axe (gitignored). Không ghi transcript secret.
Chỉ lưu metadata nguồn, tên tool, status và số lượng; các credential vẫn ở file `.env.*` riêng.

## Triển khai và giới hạn

Đã kiểm chứng image và migration trên PostgreSQL riêng. Việc sao lưu toàn DB và thay nhiều
service trên stack đang dùng bị automatic approval review từ chối do phạm vi triển khai
chưa được cho phép rõ ràng. Không thực hiện thao tác đó bằng đường vòng; stack cũ không bị
thay thế trong đợt hợp nhất này. Có thể review/commit và kiểm thử độc lập đầy đủ trước khi
xin quyền áp dụng cho stack hiện hữu.

Topology chưa có nguồn liên kết vật lý; CPU/bandwidth không có collector thì không hiển thị.
MCP read_log chỉ bật khi có mapping nguồn thật; không tự dùng nhật ký Lab. Telegram thật
không được gửi trong đợt kiểm chứng. Axe không thay thế kiểm thử screen reader bởi người dùng.

## Hồi quy hội thoại trợ lý · 02/12/2026

Lời chào ngắn như “hi” được tách khỏi luồng phân tích mạng: không gọi công cụ,
không liệt kê snapshot PostgreSQL và Gemini trả lời ngắn bằng tiếng Việt.
Phản hồi kỹ thuật được hiển thị Markdown an toàn; nội dung HTML do model trả về
được escape trước khi render. Kiểm chứng: 4 test AI, 5 test portal core và
browser E2E với Gemini thật đều đạt.

### Câu trả lời kỹ thuật tự nhiên · 02/12/2026

Agent yêu cầu Gemini trả lời như trao đổi trực tiếp với kỹ sư vận hành: nêu
kết quả quan trọng trước, gói gọn trong vài đoạn, tránh tiêu đề và danh sách
mặc định, không chép lại snapshot, không bịa số liệu và chỉ đề xuất bước tiếp
theo khi hữu ích. Browser E2E kiểm tra câu chẩn đoán thực tế có bằng chứng từ
PostgreSQL/MCP nhưng không biến thành báo cáo Markdown nhiều mục.
