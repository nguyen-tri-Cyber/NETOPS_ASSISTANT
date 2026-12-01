import { state as s, canAdmin } from "./state.js";
import {
  escapeHTML as e,
  panel,
  empty,
  table,
  formatTime as time,
} from "./core.mjs";

export function settingsView() {
  const audit = s.auditError
    ? `<div class="panel-body notice error">${e(s.auditError)}</div>`
    : s.audit.length
      ? table(
          ["Thời gian", "Vai trò", "Hành động", "Đối tượng"],
          s.audit
            .map(
              (a) =>
                `<tr><td>${e(time(a.occurred_at))}</td><td>${e(a.actor)}</td><td>${e(a.action)}</td><td>${e(a.object_type)} #${e(a.object_id)}</td></tr>`,
            )
            .join(""),
          "Tối đa 100 hoạt động gần nhất.",
        )
      : empty(
          "Chưa có nhật ký",
          "Thao tác quản trị sẽ được backend ghi vào audit log.",
        );
  return `<div class="settings-grid">${panel("Phiên kết nối", "Quyền được xác nhận bởi Monitoring API.", `<div class="panel-body"><p><strong>${s.role ? e(s.role.toUpperCase()) : "Chưa kết nối"}</strong> · ${e(s.mode === "lab" ? "Môi trường Lab" : s.mode === "production" ? "Vận hành thực tế" : "Chưa xác định môi trường")}</p><p class="muted" style="font-size:12px;margin:12px 0 20px">Token chỉ giữ trong bộ nhớ tab và được xóa khi ngắt kết nối hoặc tải lại trang.</p><button class="button" data-action="connect">${s.connected ? "Đổi token" : "Kết nối"}</button> ${s.connected ? '<button class="button danger" data-action="disconnect">Ngắt kết nối</button>' : ""}</div>`)}${panel(
    "Giao diện &amp; cập nhật",
    "Tùy chọn chỉ áp dụng trên trình duyệt này.",
    `<div class="panel-body"><label>Giao diện<select id="theme-select"><option value="system">Theo hệ thống</option><option value="light">Sáng</option><option value="dark">Tối</option></select></label><label>Tự động cập nhật<select id="refresh-interval">${[
      [30, "30 giây"],
      [60, "1 phút"],
      [120, "2 phút"],
      [0, "Thủ công"],
    ]
      .map(
        ([v, t]) =>
          `<option value="${v}" ${s.refreshSeconds === v ? "selected" : ""}>${t}</option>`,
      )
      .join(
        "",
      )}</select></label><p class="muted" style="font-size:12px">Tạm dừng cập nhật khi tab không hiển thị. Nếu backend mất kết nối, dữ liệu cũ có cảnh báo.</p></div>`,
  )}</div><div style="margin-top:20px">${panel("Vai trò &amp; phạm vi thao tác", "Backend luôn kiểm tra quyền trên mỗi yêu cầu.", `<div class="panel-body"><ul class="permission-list"><li><strong>Admin:</strong> quản lý thiết bị, chạy kiểm tra, tiếp nhận sự cố, phân tích AI và đọc nhật ký.</li><li><strong>Operator:</strong> chạy kiểm tra, tiếp nhận sự cố, phân tích AI; không đổi cấu hình thiết bị.</li><li><strong>Viewer:</strong> xem tổng quan, lịch sử, bằng chứng, sự cố, thông báo và xuất báo cáo.</li></ul><p class="muted" style="font-size:12px">Dải mạng cho phép, token, PostgreSQL, Gateway và Telegram được quản lý ở backend. Không nhập các secret đó vào form thiết bị.</p></div>`)}</div>${canAdmin() ? panel("Nhật ký quản trị", "Chỉ Admin có quyền đọc audit log.", audit) : ""}`;
}

export function labView() {
  return `<div class="notice">Khu vực thực hành độc lập. Chương 7 có thể chạy mock/connected/real theo cấu hình V1; dữ liệu mô phỏng không được đưa vào dashboard vận hành.</div><div class="section-grid">${panel("Lab · Trợ lý AI Chương 7", "Giữ nguyên luồng thực hành V1 và hợp đồng streaming.", `<div class="panel-body"><h3>Thực hành chẩn đoán với AI Agent</h3><p class="muted" style="margin:12px 0 24px">Khám phá gọi công cụ, bằng chứng, usage và luồng SSE trong giao diện Lab riêng. Nhãn chế độ sẽ cho biết dữ liệu đang được mô phỏng hay đo thực.</p><a class="button primary" href="/lab/chapter7">Mở giao diện Lab ↗</a></div>`)}${panel("Tài liệu thực hành", "Các bài thực hành và tiêu chí kiểm chứng.", `<div class="panel-body"><ul class="permission-list"><li>Lab 7.1 · Gateway, streaming và retry.</li><li>Lab 7.2 · MCP và gọi công cụ.</li><li>Lab 7.3 · TLS, chứng chỉ và bằng chứng mạng.</li></ul><a class="button" href="/lab/guide" target="_blank" rel="noopener">Đọc tài liệu Chương 7 ↗</a></div>`)}</div>`;
}
