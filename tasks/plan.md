# Kế hoạch hợp nhất sản phẩm V1/V2

Theo `docs/25_UNIFIED_PRODUCT_SPEC.md`:

1. Auth/session DB + CSRF/RBAC, migration và tests bảo mật.
2. Diagnostics thực, lưu nguồn; topology và telemetry chỉ từ dữ liệu xác thực.
3. Agent/Gemini/MCP product flow có context PostgreSQL và ràng buộc device.
4. Login/auto session, chat, tools, topology/telemetry; bỏ Lab khỏi product navigation.
5. Compose một cổng, E2E PostgreSQL/browser, hồi quy Lab, tài liệu, review và commit.

## Lịch sử triển khai cổng V2

Theo [đặc tả](../docs/22_PORTAL_UX_SPEC.md), giữ nguyên backend monitoring.

1. Kiểm thử hợp đồng session và tuyến portal/Lab/proxy; bổ sung lớp phục vụ chung.
2. Shell tiếng Việt, sidebar, theme, onboarding và state kết nối có phân quyền.
3. Tổng quan/thiết bị/giám sát/báo cáo với dữ liệu API và lịch sử thực.
4. Sự cố/thông báo/AI/bằng chứng trực quan; dialog và trạng thái lỗi.
5. Kiểm thử API, JS, trình duyệt desktop/mobile; review, tài liệu, commit nhánh hiện tại.

Rủi ro: backend hoặc Gemini vắng mặt → thông báo rõ, giữ bằng chứng;
rate limit → polling có giới hạn, tạm dừng tab ẩn; không coi dataset giới hạn là toàn bộ lịch sử.
