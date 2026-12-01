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
          ["Thời gian", "Người thực hiện", "Hành động", "Đối tượng"],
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
          "Thao tác quản trị sẽ được ghi vào audit log.",
        );
  const account = panel(
    "Tài khoản hiện tại",
    "Quyền được áp dụng cho mọi thao tác.",
    `<div class="panel-body"><h3>${e(s.username)} · ${e(s.role?.toUpperCase())}</h3><p class="muted" style="margin:12px 0 20px">Phiên đăng nhập dùng cookie HttpOnly. Dữ liệu tự đồng bộ, không cần kết nối API thủ công.</p><button class="button" data-action="disconnect">Đăng xuất</button></div>`,
  );
  const preferences = panel(
    "Giao diện &amp; cập nhật",
    "Tùy chọn trên trình duyệt này.",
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
      )}</select></label><p class="muted">Tạm dừng đồng bộ khi tab ẩn, dialog mở hoặc AI đang chạy.</p></div>`,
  );
  const users = panel(
    "Tài khoản người dùng",
    "Cấp quyền theo vai trò; mật khẩu không hiển thị lại.",
    table(
      ["Tên đăng nhập", "Vai trò", "Trạng thái"],
      s.users
        .map(
          (u) =>
            `<tr><td>${e(u.username)}</td><td>${e(u.role)}</td><td>${u.enabled ? "Hoạt động" : "Tạm khóa"}</td></tr>`,
        )
        .join(""),
    ),
    '<button class="button primary" data-action="create-user">Cấp tài khoản</button>',
  );
  const permissions = panel(
    "Vai trò &amp; phạm vi thao tác",
    "Backend kiểm tra quyền cho từng yêu cầu.",
    `<div class="panel-body"><ul class="permission-list"><li><strong>Admin:</strong> quản lý thiết bị, cấp tài khoản, chạy chẩn đoán, AI và đọc nhật ký.</li><li><strong>Operator:</strong> kiểm tra thiết bị, chẩn đoán, tiếp nhận sự cố và dùng AI; không sửa cấu hình thiết bị.</li><li><strong>Viewer:</strong> đọc dashboard, lịch sử, topology, telemetry, bằng chứng và báo cáo.</li></ul><p class="muted">Gateway, MCP, phạm vi mạng và các secret được cấu hình tại backend.</p></div>`,
  );
  return `<div class="settings-grid">${account}${preferences}</div><div style="margin-top:20px">${permissions}${canAdmin() ? users + panel("Nhật ký quản trị", "Chỉ Admin có quyền đọc audit log.", audit) : ""}</div>`;
}
