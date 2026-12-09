import { state as s, canOperate } from "./state.js";
import {
  escapeHTML as e,
  badge,
  deviceState,
  networkSummary,
  filterIncidents,
  incidentOpen,
  incidentState,
  empty,
  panel,
  table,
  actionButton as btn,
  formatTime as time,
  durationSince,
  number,
  tooltip,
} from "./core.mjs";
import { scopedDevices, classification, categories, measurementHelp } from "./targets.mjs";
import { chatView } from "./chat-view.js";
import { deviceOptions } from "./network-views.js";

const workspaceDevices = () => scopedDevices(s.devices, s.targetCategory);
const workspaceIncidents = () => {
  const ids = new Set(workspaceDevices().map(d => d.id));
  return s.incidents.filter(i => ids.has(i.device_id));
};
export function incidentsView() {
  const rows = filterIncidents(workspaceIncidents(), s.incidentStatus, s.incidentDevice);
  const unackCount = workspaceIncidents().filter(
    (i) => incidentOpen(i) && !i.acknowledged_at,
  ).length;
  const ackCount = workspaceIncidents().filter(
    (i) => incidentOpen(i) && !!i.acknowledged_at,
  ).length;
  const recCount = workspaceIncidents().filter((i) => !!i.recovered_at).length;

  const tabs = [
    ["", "Tất cả"],
    ["open", "Đang mở"],
    ["unacknowledged", "Chưa xác nhận"],
    ["acknowledged", "Đã xác nhận"],
    ["recovered", "Đã phục hồi"],
    ["superseded", "Đã thay đổi định danh"],
  ]
    .map(
      ([val, label]) =>
        `<button type="button" class="${s.incidentStatus === val ? "active" : ""}" data-action="incident-tab" data-id="${val}">${label}</button>`,
    )
    .join("");

  const body = rows
    .map((i) => {
      const d = s.devices.find((x) => x.id === i.device_id);
      const endedAt = i.superseded_at || i.recovered_at;
      const timeLabel = i.superseded_at ? 'Đổi định danh: ' + time(endedAt) :
        endedAt ? 'Phục hồi: ' + time(endedAt) : 'Mở ' + durationSince(i.opened_at, Date.now());
      return `<tr><td><button type="button" class="link-button device-name" data-action="incident-drawer" data-id="${i.id}">Sự cố #${i.id}</button><small class="mono ${incidentOpen(i) ? "red" : ""}">${e(i.summary)}</small></td><td>${e(d?.name || "#" + i.device_id)}${d ? `<small class="target-kind">${e(classification(d))}</small>` : ""}</td><td>${badge(i.severity)}</td><td>${badge(incidentState(i))}</td><td class="num">${e(time(i.opened_at))}<br><small>${e(timeLabel)}</small></td><td><div class="row-actions">${btn("incident", i.id, canOperate() ? "Phân tích AI" : "Bằng chứng")}${incidentOpen(i) && !i.acknowledged_at && canOperate() ? btn("acknowledge", i.id, "Xác nhận") : ""}</div>${i.acknowledged_at ? `<small>${e(i.acknowledged_by)} · ${e(time(i.acknowledged_at))}</small>` : ""}</td></tr>`;
    })
    .join("");

  return `<div class="info-grid" style="margin-bottom:14px"><div class="info-cell"><small>Chưa xác nhận</small><strong class="num ${unackCount ? "red" : ""}">${unackCount}</strong></div><div class="info-cell"><small>Đã xác nhận, chưa phục hồi</small><strong class="num ${ackCount ? "amber" : ""}">${ackCount}</strong></div><div class="info-cell"><small>Đã phục hồi</small><strong class="num green">${recCount}</strong></div></div><div class="tabs">${tabs}</div><div class="filters"><label>Thiết bị<select id="incident-device">${deviceOptions(s.incidentDevice, "Tất cả thiết bị")}</select></label><label>Trạng thái sự cố<select id="incident-status">${[
    ["", "Tất cả trạng thái"],
    ["open", "Đang mở"],
    ["unacknowledged", "Chưa xác nhận"],
    ["acknowledged", "Đã xác nhận, chưa phục hồi"],
    ["recovered", "Đã phục hồi"],
    ["superseded", "Đã thay đổi định danh"],
  ]
    .map(
      ([v, t]) =>
        `<option value="${v}" ${s.incidentStatus === v ? "selected" : ""}>${t}</option>`,
    )
    .join(
      "",
    )}</select></label></div>${panel("Theo dõi sự cố", `Hiển thị ${rows.length} / ${workspaceIncidents().length} sự cố gần nhất · ${tooltip("incident", "Sự cố được mở sau 3 phép đo thất bại liên tiếp, phục hồi sau 2 phép đo thành công. Xác nhận chỉ ghi nhận người đã tiếp nhận.")}`, body ? table(["Sự cố", "Thiết bị", "Mức độ", "Trạng thái", "Thời gian", "Thao tác"], body, "Tối đa 500 sự cố gần nhất. Xác nhận sự cố không có nghĩa là sự cố đã phục hồi.") : empty(workspaceIncidents().length ? "Không có sự cố phù hợp" : "Chưa ghi nhận sự cố", workspaceIncidents().length ? "Thử thay đổi bộ lọc thiết bị hoặc trạng thái." : "Sự cố sẽ xuất hiện khi hệ thống ghi nhận đủ số phép đo thất bại."))}`;
}

export function notificationsView() {
  const body = s.notifications.filter(n => !s.targetCategory || n.target_category === s.targetCategory ||
    (!n.target_category && workspaceIncidents().some(i => i.id === n.incident_id)))
    .map(
      (n) =>
        `<tr><td class="num">#${n.id}</td><td><button type="button" class="link-button" data-action="incident" data-id="${n.incident_id}">Sự cố #${n.incident_id}</button></td><td>${e(n.event === "opened" ? "Phát sinh sự cố" : n.event === "recovered" ? "Đã phục hồi" : n.event)}</td><td>${e(n.channel)}</td><td>${badge(n.status)}</td><td class="num">${n.attempts}</td><td class="num">${e(time(n.created_at))}</td><td class="num">${e(time(n.sent_at))}</td><td>${n.status === "failed" && canOperate() ? btn("retry-notification", n.id, "Gửi lại") : ""}${n.next_attempt_at && n.status === "failed" ? `<small>Lần thử tới: ${e(time(n.next_attempt_at))}</small>` : ""}</td></tr>`,
    )
    .join("");
  return `<div class="notice info">Thông báo được gửi theo cấu hình backend. Hệ thống chỉ tạo bản ghi Telegram khi bot token và chat ID đã được cấu hình; giao diện không tự gửi lại thông báo.</div>${panel("Nhật ký thông báo", "Trạng thái giao nhận thực tế từ PostgreSQL.", body ? table(["ID", "Sự cố", "Sự kiện", "Kênh", "Trạng thái", "Số lần thử", "Tạo lúc", "Gửi lúc"], body, "Tối đa 500 bản ghi gần nhất.") : empty("Chưa có thông báo", "Kiểm tra cấu hình Telegram ở backend. Thông báo được ghi nhận khi sự cố phát sinh hoặc phục hồi."))}`;
}

function fleetEvidenceBody() {
  const summary = networkSummary(workspaceDevices());
  const counts = [
    ["total", "Đã khai báo"], ["online", "Trực tuyến"],
    ["offline", "Phép đo không đạt"], ["unknown", "Chưa đo"],
    ["disabled", "Tạm dừng"], ["unauthorized", "Chưa cấp phép"],
  ];
  const rows = workspaceDevices().map((d) => `<tr><td><button type="button" class="link-button device-name" data-action="evidence" data-id="${e(d.id)}">${e(d.name)}</button><small class="fleet-address">${e(d.host || "—")}</small><small class="target-kind">${e(classification(d))}</small></td><td class="mono">${e(String(d.service_type).toUpperCase())}${d.port ? ":" + e(d.port) : ""}</td><td>${badge(deviceState(d))}</td></tr>`).join("");
  return `<div class="panel-body fleet-evidence"><h3>${e(categories[s.targetCategory] || "Tổng quan tất cả thiết bị")}</h3><p class="form-help">Dữ liệu monitoring đã lưu · Đồng bộ: ${e(time(s.updated))}. Trạng thái theo phép đo gần nhất; tạm dừng và chưa cấp phép được tính riêng.</p><div class="info-grid fleet-summary">${counts.map(([status, label]) => `<div class="info-cell"><small>${label}</small><strong class="num" data-fleet-status="${status}">${number(summary[status])}</strong></div>`).join("")}</div>${rows ? table(["Thiết bị / Địa chỉ", "Dịch vụ", "Trạng thái"], rows, "Chọn tên thiết bị để xem bằng chứng đo chi tiết.") : empty("Chưa có thiết bị", "Thêm thiết bị ở mục Thiết bị để bắt đầu giám sát.")}</div>`;
}

function evidenceBody() {
  const data = s.evidence;
  if (!s.evidenceDevice) return fleetEvidenceBody();
  if (!data) return empty("Chưa có bằng chứng", "Tải lại bằng chứng của thiết bị đã chọn.");
  const ev = data.evidence,
    checks = ev.checks || [],
    assessment = data.assessment;
  const last = checks[0];
  return `<div class="panel-body"><div class="info-grid"><div class="info-cell"><small>Trạng thái đo gần nhất</small><strong style="margin-top:6px">${badge(ev.measured_status)}</strong></div><div class="info-cell"><small>Lần đo gần nhất</small><strong style="font-size:12px" class="num">${e(time(last?.at))}</strong></div><div class="info-cell"><small>Dịch vụ</small><strong>${e(ev.service_type.toUpperCase())}</strong><small>${e(classification(ev))}</small></div></div><div class="evidence-sections"><section><h3>Kết quả đã đo</h3><p class="form-help">${e(measurementHelp(ev))}</p>${last ? `<ul><li>${last.ok ? "Phép kiểm tra thành công" : "Phép kiểm tra thất bại"} tại ${e(time(last.at))}.</li><li>Độ trễ: ${last.latency_ms == null ? "chưa có" : number(last.latency_ms) + " ms"}.</li>${last.http_status != null ? `<li>Mã phản hồi HTTP: ${last.http_status}.</li>` : ""}${last.error_code ? `<li>Mã lỗi: <span class="mono">${e(last.error_code)}</span>.</li>` : ""}${last.cert_expires_at ? `<li>Chứng chỉ TLS hết hạn: ${e(time(last.cert_expires_at))}.</li>` : ""}</ul>` : "<p>Chưa có kết quả đo. Chờ worker hoặc chạy kiểm tra khi đủ quyền.</p>"}</section><section><h3>Giả thuyết &amp; dữ liệu còn thiếu</h3><p>Phép đo khả dụng chưa đủ để xác định nguyên nhân gốc. Cần đối chiếu cấu hình, đường truyền và dịch vụ liên quan.</p><p>${assessment.hypotheses?.length ? "Có giả thuyết cần được kiểm chứng thêm." : "Chưa có giả thuyết được xác nhận."}</p><p>AI chỉ đưa gợi ý; không tự thay đổi cấu hình mạng.</p></section></div>${checks.length ? `<div style="margin-top:14px">${table(["Thời điểm đo", "Kết quả", "Độ trễ (ms)", "HTTP", "Mã lỗi"], checks.map((c) => `<tr><td class="num">${e(time(c.at))}</td><td>${badge(c.ok ? "online" : "offline")}</td><td class="num">${c.latency_ms == null ? "—" : number(c.latency_ms)}</td><td class="num">${e(c.http_status ?? "—")}</td><td class="mono">${e(c.error_code || "—")}</td></tr>`).join(""))}</div>` : ""}<details><summary>Dữ liệu kỹ thuật đã lọc (JSON)</summary><pre>${e(JSON.stringify(data, null, 2))}</pre></details><div class="ai-toolbar"><p>AI tra cứu dữ liệu theo quyền của bạn. Câu hỏi được gửi tới provider đang cấu hình; mật khẩu, token và log thô được loại trừ.</p>${canOperate() ? `<button class="button primary" data-action="diagnose" ${s.aiBusy ? "disabled" : ""}>${s.aiBusy ? "Đang phân tích…" : "✧ Phân tích bằng AI"}</button>${s.aiBusy ? '<button class="button" data-action="cancel-ai">Dừng phân tích</button>' : ""}` : '<span class="status-badge">Viewer · Chỉ đọc bằng chứng</span>'}</div></div>`;
}

export function aiView() {
  const d = s.devices.find((d) => String(d.id) === String(s.evidenceDevice));
  const i = s.incidentContext;
  const context = (s.aiContextNotice ? `<div class="notice info" role="status">${e(s.aiContextNotice)}</div>` : "") + (i && d && String(i.device_id) === String(d.id)
    ? `<div class="context"><strong>Ngữ cảnh: Sự cố #${i.id} · ${e(d?.name || "#" + i.device_id)}</strong><br>${e(i.summary)} · Mở lúc ${e(time(i.opened_at))}. Bằng chứng bên dưới là các phép đo gần nhất của thiết bị, có thể sau thời điểm sự cố.</div>`
    : "");
  const body = s.evidenceLoading
    ? '<div class="panel-body" aria-busy="true"><div class="skeleton big"></div><p>Đang thu thập bằng chứng đo…</p></div>'
    : s.evidenceError
      ? `<div class="panel-body"><div class="notice error">${e(s.evidenceError)}</div><button class="button" data-action="retry-evidence">Tải lại bằng chứng</button></div>`
      : evidenceBody();
  return `<div class="filters"><label>Thiết bị cần phân tích<select id="ai-device" ${s.aiBusy ? "disabled" : ""}>${deviceOptions(s.evidenceDevice, "Tổng quan tất cả thiết bị")}</select></label></div>${context}<div class="split">${chatView()}${panel("Bằng chứng", "Bằng chứng trước · Nhận định sau · Không tự động sửa cấu hình", body, tooltip("evidence", "Bằng chứng là kết quả kiểm tra đã lưu. AI có thể sai; cần phân biệt dữ kiện, giả thuyết và thông tin còn thiếu."))}</div>`;
}
