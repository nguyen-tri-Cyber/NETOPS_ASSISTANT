import { state as s, canAdmin } from "./state.js";
import { approvalsPanel } from './approval-view.mjs';
import {
  escapeHTML as e,
  panel,
  empty,
  table,
  badge,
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
                `<tr><td class="num">${e(time(a.occurred_at))}</td><td>${e(a.actor)}</td><td class="mono">${e(a.action)}</td><td class="mono">${e(a.object_type)} #${e(a.object_id)}</td></tr>`,
            )
            .join(""),
          "Các hoạt động gần nhất đã tải.",
        )
      : empty(
          "Chưa có nhật ký",
          "Thao tác quản trị sẽ được ghi vào audit log.",
        );
  const account = panel(
    "Tài khoản hiện tại",
    "Quyền được áp dụng cho mọi thao tác.",
    `<div class="panel-body"><div class="service-row"><div><b>${e(s.username || "Người dùng")}</b><small>Vai trò ${e(s.role?.toUpperCase())}</small></div>${badge(s.role || "viewer")}</div><p class="muted" style="margin:12px 0 14px;font-size:12px">Phiên đăng nhập dùng cookie HttpOnly. Dữ liệu tự đồng bộ, không cần kết nối API thủ công.</p><button class="button" data-action="disconnect">Đăng xuất</button></div>`,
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
      )}</select></label><p class="muted" style="font-size:11px">Tạm dừng đồng bộ khi tab ẩn, dialog mở hoặc AI đang chạy.</p></div>`,
  );
  const users = panel(
    "Tài khoản người dùng",
    "Cấp quyền theo vai trò; mật khẩu không hiển thị lại.",
    table(
      ["Tên đăng nhập", "Vai trò", "Trạng thái"],
      s.users
        .map(
          (u) =>
            `<tr><td><strong>${e(u.username)}</strong></td><td>${badge(u.role)}</td><td>${badge(u.enabled ? "online" : "disabled")}</td></tr>`,
        )
        .join(""),
    ),
    '<button class="button primary" data-action="create-user">+ Cấp tài khoản</button>',
  );
  const permissions = panel(
    "Vai trò &amp; phạm vi thao tác",
    "Backend kiểm tra quyền cho từng yêu cầu.",
    `<div class="panel-body"><ul class="permission-list"><li><strong>Admin:</strong> quản lý thiết bị, cấp tài khoản, chạy chẩn đoán, AI và đọc nhật ký.</li><li><strong>Operator:</strong> kiểm tra thiết bị, chẩn đoán, tiếp nhận sự cố và dùng AI; không sửa cấu hình thiết bị.</li><li><strong>Viewer:</strong> đọc dashboard, lịch sử, topology, telemetry, bằng chứng và báo cáo.</li></ul><p class="muted" style="font-size:11px">Gateway, MCP, phạm vi mạng và các secret được cấu hình tại backend.</p></div>`,
  );
  const telegram = canAdmin() && s.telegram ? panel("Thông báo Telegram", "Chọn người nhận cảnh báo sự cố.",
    `<div class="panel-body"><label>Người nhận (Chat ID hoặc @tên_kênh, phân cách bằng dấu phẩy)<input id="telegram-recipients" value="${e(s.telegram.chat_ids.join(', '))}" maxlength="1000"></label><label><input type="checkbox" id="telegram-enabled" ${s.telegram.enabled ? 'checked' : ''}> Bật cảnh báo</label><p class="muted">${s.telegram.token_configured ? 'Bot đã được cấu hình.' : 'Chưa cấu hình bot. Quản trị viên cần đặt token mới ở máy chủ.'}</p><button class="button primary" data-action="save-telegram">Lưu người nhận</button></div>`) : "";
  return `<div class="settings-grid">${account}${preferences}</div><div style="margin-top:14px">${canAdmin()?approvalsPanel(s.proposals,s.approvalError,s.approvalNext):''}${permissions}${canAdmin() ? users + telegram + panel("Nhật ký quản trị", "Chỉ Admin có quyền đọc audit log.", audit, '<button class="button" data-action="older-audit">Tải bản ghi cũ hơn</button>') : ""}</div>`;
}
