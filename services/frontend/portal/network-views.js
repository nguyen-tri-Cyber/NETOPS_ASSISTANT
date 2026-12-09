import { state as s, canAdmin, canOperate } from "./state.js";
import {
  escapeHTML as e,
  badge,
  incidentOpen,
  deviceState,
  deviceKindIcon,
  networkSummary,
  filterDevices,
  empty,
  panel,
  table,
  actionButton as btn,
  formatTime as time,
  durationSince,
  number,
  tooltip,
  historyWindow,
  icon,
} from "./core.mjs";
import { latencyChart } from "./chart.js";
import { scopedDevices, categories, targetKinds, kindOf, kindLabel, classification, categoryCards, measurementHelp, icmpSampleText, icmpStatsFor } from './targets.mjs';
import { overviewLatencySelection, latencyTitle } from './overview-latency.mjs';

const workspaceDevices = () => scopedDevices(s.devices, s.targetCategory);
const workspaceIncidents = () => {
  const ids = new Set(workspaceDevices().map(d => d.id));
  return s.incidents.filter(i => ids.has(i.device_id));
};

export function setupView() {
  return panel(
    "Bắt đầu giám sát mạng",
    "Tài khoản đã đăng nhập; dữ liệu được đồng bộ tự động.",
    `<div class="empty"><span class="empty-icon" aria-hidden="true">◎</span><h2>Thêm thiết bị đầu tiên</h2><p>Khai báo thiết bị thuộc phạm vi được phép. Hệ thống sẽ tự kiểm tra, lưu lịch sử và theo dõi sự cố.</p>${canAdmin() ? '<button class="button primary" data-action="add">+ Thêm thiết bị đầu tiên</button>' : "<p>Liên hệ Admin để khai báo thiết bị; dữ liệu sẽ tự xuất hiện khi thiết bị được thêm.</p>"}</div>`,
  );
}

export function statCards(interactive = false) {
  const n = networkSummary(workspaceDevices()),
    open = workspaceIncidents().filter(incidentOpen);
  const items = [
    [
      "Mục tiêu đã khai báo",
      n.total,
      `${n.disabled} tạm dừng · ${n.unauthorized} chưa cấp phép`,
      "devices",
      "",
      "all",
    ],
    [
      "Đang trực tuyến",
      n.online,
      "Theo trạng thái phép đo gần nhất",
      "check",
      "positive",
      "online",
    ],
    [
      "Phép đo không đạt",
      n.offline,
      `${n.unknown} thiết bị chưa có phép đo`,
      "incidents",
      n.offline ? "negative" : "",
      "offline",
    ],
    [
      "Sự cố đang mở",
      open.length,
      `${open.filter((i) => !i.acknowledged_at).length} chưa xác nhận · 500 gần nhất`,
      "notifications",
      open.length ? "caution" : "",
      "incidents",
    ],
  ];
  return `<div class="stats">${items
    .map(([label, value, note, ico, cls, target]) =>
      interactive
        ? `<button type="button" class="stat stat-action ${cls}" data-action="kpi" data-id="${target}"><div class="stat-label"><span>${label}</span><span class="stat-symbol">${icon(ico)}</span></div><div class="stat-number">${number(value)}</div><p class="stat-note">${e(note)}</p></button>`
        : `<div class="stat ${cls}"><div class="stat-label"><span>${label}</span><span class="stat-symbol">${icon(ico)}</span></div><div class="stat-number">${number(value)}</div><p class="stat-note">${e(note)}</p></div>`,
    )
    .join("")}</div>`;
}

function overviewServicesStrip() {
  const map = [
    ["agent", "AI Agent"],
    ["gateway", "LLM Gateway"],
    ["mcp_tools", "MCP Tools"],
  ];
  const items = map
    .map(([key, label]) => {
      const info = s.services?.[key];
      const dotCls = !info ? "muted" : info.available ? "green" : "red";
      const statusText = !info
        ? "Chưa kiểm tra"
        : info.available
          ? info.mode
          : "Không kết nối";
      return `<span class="s-item"><span class="dot ${dotCls}"></span><span>${label}</span><span class="muted">${e(statusText)}</span></span><i class="divider" aria-hidden="true"></i>`;
    })
    .join("");
  return `<div class="status-strip"><span class="strip-label">Thành phần hệ thống</span>${items}<span class="s-item muted">Nguồn: /api/v2/services</span></div>`;
}

export function overviewLatencyPanel() {
  const { category, devices, device } = overviewLatencySelection(s);
  const checks = device && String(device.id) === String(s.overviewDevice)
    ? historyWindow(s.overviewChecks.filter(c => String(c.device_id) === String(device.id)), s.overviewHours) : [];
  const filters = `<div class="panel-body"><div class="form-grid"><label>Phân hệ<select id="overview-category">${Object.entries(categories).map(([key, label]) => `<option value="${key}" ${category === key ? 'selected' : ''}>${e(label)}</option>`).join('')}</select></label><label>Mục tiêu hiển thị<select id="overview-device" ${devices.length ? '' : 'disabled'}>${devices.length ? devices.map(d => `<option value="${d.id}" ${d.id === device?.id ? 'selected' : ''}>${e(d.name)} · ${e(d.service_type.toUpperCase())}</option>`).join('') : '<option value="">Chưa có mục tiêu</option>'}</select></label></div>${device ? `<p class="form-help">${e(measurementHelp(device))}</p>` : ''}</div>`;
  const range = `<div class="range" role="group" aria-label="Khoảng thời gian biểu đồ">${[[1, '1h'], [24, '24h'], [168, '7d']].map(([hrs, label]) => `<button type="button" data-action="overview-range" data-id="${hrs}" class="${s.overviewHours === hrs ? 'active' : ''}">${label}</button>`).join('')}</div>`;
  const chart = !device ? empty('Chưa có mục tiêu trong phân hệ này', `Thêm mục tiêu ở mục ${categories[category]} để bắt đầu giám sát.`)
    : s.overviewChecksLoading ? '<div class="panel-body" aria-busy="true"><div class="skeleton big"></div></div>'
    : `<div class="chart-wrap">${latencyChart(checks, true)}</div>`;
  return panel(latencyTitle(device), categories[category], filters + chart, range,
    device ? `<span>Phép đo ${e(device.service_type.toUpperCase())} · ms</span><button type="button" class="link-button" data-action="history" data-id="${device.id}">Xem đầy đủ →</button>` : '');
}

export function overviewView() {
  if (!workspaceDevices().length) return categoryCards(s.devices, s.incidents) + statCards(true) + setupView();
  const n = networkSummary(workspaceDevices()),
    open = workspaceIncidents().filter(incidentOpen),
    needs = open.filter((i) => !i.acknowledged_at);
  const uncertain = n.unknown + n.disabled + n.unauthorized;
  const freshness = s.overviewFreshness;
  let health = "Đang kiểm tra độ mới của phép đo";
  if (freshness?.unavailable) health = "Chưa xác minh được độ mới của phép đo";
  else if (freshness?.overdue) health = `${freshness.overdue} mục tiêu quá hạn phép đo`;
  else if (freshness && n.offline) health = `${n.offline} mục tiêu có phép đo không đạt`;
  else if (freshness && uncertain) health = `${uncertain} thiết bị cần kiểm tra cấu hình hoặc chờ phép đo`;
  else if (freshness) health = "Các mục tiêu đang giám sát có phép đo gần nhất đạt";
  const healthStyle = !freshness || freshness.unavailable || freshness.overdue ? "warning" :
    n.offline ? "danger" : uncertain ? "warning" : "";
  const overdueNames = freshness?.overdue_targets?.map((row) => row.name).join(", ");
  const freshnessDetails = freshness?.observed_at
    ? `<p>Kiểm tra độ mới lúc ${e(time(freshness.observed_at))}${overdueNames ? " · Quá hạn " + e(overdueNames) : ""}</p>`
    : "";

  const priority = [...open]
    .sort(
      (a, b) =>
        Number(!!a.acknowledged_at) - Number(!!b.acknowledged_at) ||
        Number(b.severity === "critical") - Number(a.severity === "critical") ||
        b.id - a.id,
    )
    .slice(0, 5)
    .map((i) => {
      const d = s.devices.find((x) => x.id === i.device_id);
      const note = s.notifications.find((x) => x.incident_id === i.id);
      const noteLine = note
        ? `<span class="muted">Telegram · ${e(note.status === "sent" ? "đã gửi" : note.status)}</span>`
        : '<span class="muted">Chưa có bản ghi thông báo</span>';
      return `<div class="incident-row"><span class="incident-bar ${i.acknowledged_at ? "ack" : ""}"></span><div><h3><button type="button" class="link-button" data-action="incident-drawer" data-id="${i.id}">${e(d?.name || "Thiết bị #" + i.device_id)}</button> <span class="muted mono">#${i.id}</span></h3><div style="margin:4px 0">${badge(i.severity)}</div><p>${e(i.summary)}</p><p>${e(time(i.opened_at))} · ${i.acknowledged_at ? "Đã xác nhận" : "Chưa xác nhận"} · ${noteLine}</p></div><div class="incident-side"><span class="incident-age num">${e(durationSince(i.opened_at))}</span>${btn("incident", i.id, "Phân tích →")}</div></div>`;
    })
    .join("");

  const bars = ["online", "offline", "unknown", "disabled", "unauthorized"]
    .map(
      (status) =>
        `<div><div class="bar-label"><span>${badge(status)}</span><strong class="num">${n[status]} / ${n.total}</strong></div><div class="bar-track"><div class="bar-fill ${status}" style="width:${(n[status] / n.total) * 100}%"></div></div></div>`,
    )
    .join("");

  const prioritizedDevices = [...workspaceDevices()]
    .sort((a, b) => {
      const rank = (x) =>
        x.status === "offline" ? 0 : x.status === "unknown" ? 1 : 2;
      return rank(a) - rank(b) || b.id - a.id;
    })
    .slice(0, 7);

  return categoryCards(s.devices, s.incidents) + `<div class="health-strip ${healthStyle}"><div><div class="health-title">${e(health)}</div><p>${needs.length} sự cố cần xác nhận · ${s.refreshSeconds ? "Tự cập nhật mỗi " + s.refreshSeconds + " giây" : "Cập nhật thủ công"} · ${e(s.mode === "lab" ? "Môi trường Lab" : "Dữ liệu vận hành")}</p>${freshnessDetails}</div><a class="button small" href="#monitoring">Xem giám sát →</a></div>${statCards(true)}<div class="section-grid">${panel("Sự cố đang mở", `${needs.length} chưa tiếp nhận · ${open.length - needs.length} đã tiếp nhận`, priority ? `<div class="incident-list">${priority}</div>` : empty("Chưa có sự cố đang mở", "Các sự cố sẽ xuất hiện tại đây khi backend ghi nhận chuỗi phép đo thất bại."), "", '<span>Xác nhận không đồng nghĩa phục hồi</span><a class="link-button" href="#incidents">Mở hàng đợi →</a>')}${overviewLatencyPanel()}</div>${panel("Thiết bị &amp; dịch vụ", `${workspaceDevices().length} mục tiêu · ưu tiên phép đo không đạt`, deviceTable(prioritizedDevices, false), '<a class="link-button" href="#devices">Xem toàn bộ →</a>')}${panel("Phân bố trạng thái thiết bị", "Trạng thái gần nhất được lưu bởi hệ thống monitoring.", `<div class="metric-bars metric-bars-grid">${bars}</div>`)}${overviewServicesStrip()}`;
}

function deviceTable(devices, full = true) {
  const rows = devices
    .map(
      (d) =>
        `<tr><td><div class="dev-cell"><span class="dev-icon">${icon(d.target_category === 'infrastructure' ? 'devices' : deviceKindIcon(d.service_type))}</span><div><button type="button" class="link-button device-name" data-action="device-drawer" data-id="${d.id}">${e(d.name)}</button><small>#${d.id} · ${e(d.host)}</small><span class="target-kind">${e(classification(d))}</span></div></div></td><td><span class="mono">${e(d.service_type.toUpperCase())}${d.port ? ":" + d.port : ""}</span><br><small>Chu kỳ ${d.interval_seconds}s</small></td><td>${badge(deviceState(d))}</td><td class="num">${e(time(d.next_check_at))}</td><td><div class="row-actions">${["router","switch"].includes(d.target_kind) ? btn("snmp", d.id, "SNMP") : ""}${btn("history", d.id, "Lịch sử")}${btn("evidence", d.id, "Bằng chứng")}${full && canOperate() ? btn("check", d.id, "Kiểm tra", !d.enabled || !d.authorized ? 'disabled title="Cần bật và cấp phép thiết bị"' : "") : ""}${full && canAdmin() ? btn("edit", d.id, "Sửa") + btn("delete", d.id, "Xóa") : ""}</div></td></tr>`,
    )
    .join("");
  return table(
    [
      "Mục tiêu / Địa chỉ",
      "Phép đo",
      "Trạng thái đo",
      "Lần kiểm tra tiếp theo",
      "Thao tác",
    ],
    rows,
  );
}
export function devicesView() {
  const devices = workspaceDevices();
  const rows = filterDevices(devices, s.query, s.deviceStatus, s.deviceService).filter(d => !s.deviceKind || kindOf(d) === s.deviceKind);
  const serviceFilter = `<label>Phép đo<select id="device-service"><option value="">Tất cả phép đo</option>${["icmp", "dns", "tcp", "http", "https", "tls"].map((service) => `<option value="${service}" ${s.deviceService === service ? "selected" : ""}>${service === "icmp" ? "Ping · ICMP" : service.toUpperCase()}</option>`).join("")}</select></label>`;
  const kinds = Object.entries(targetKinds).filter(([, value]) => !s.targetCategory || value[0] === s.targetCategory);
  const kindFilter = `<label>Loại mục tiêu<select id="device-kind"><option value="">Tất cả loại</option>${kinds.map(([kind, [, label]]) => `<option value="${kind}" ${s.deviceKind === kind ? "selected" : ""}>${e(label)}</option>`).join("")}</select></label>`;
  return `${statCards(false)}<div class="filters target-filters"><label>Tìm mục tiêu<input id="device-query" type="search" placeholder="Tên hoặc địa chỉ…" value="${e(s.query)}"></label>${kindFilter}${serviceFilter}<label>Trạng thái<select id="device-status"><option value="">Tất cả trạng thái</option>${["online", "offline", "unknown", "disabled", "unauthorized"].map((x) => `<option value="${x}" ${s.deviceStatus === x ? "selected" : ""}>${{ online: "Phép đo đạt", offline: "Phép đo không đạt", unknown: "Chưa đo", disabled: "Tạm dừng", unauthorized: "Chưa cấp phép" }[x]}</option>`).join("")}</select></label></div>${panel("Danh sách mục tiêu", `${rows.length} / ${devices.length} mục tiêu · ${canAdmin() ? "Bạn có quyền quản lý cấu hình." : canOperate() ? "Bạn có quyền chạy kiểm tra." : "Phiên chỉ đọc."}`, rows.length ? deviceTable(rows) : empty("Không có thiết bị phù hợp", devices.length ? "Thử tìm bằng tên khác hoặc bỏ bộ lọc." : "Chưa có mục tiêu trong phân hệ này. Thêm mục tiêu để bắt đầu giám sát.", '<button class="button" data-action="clear-device-filter">Xóa bộ lọc</button>'))}`;

}

export function deviceOptions(selected = "", placeholder = "Chọn thiết bị") {
  return `<option value="">${placeholder}</option>${workspaceDevices().map((d) => `<option value="${d.id}" ${String(d.id) === String(selected) ? "selected" : ""}>${e(d.name)} · ${e(kindLabel(d))} · ${e(d.service_type.toUpperCase())}</option>`).join("")}`;
}
export function historyView() {
  if (!s.devices.length) return setupView();
  const device = s.devices.find(d => String(d.id) === String(s.selected));
  const checks = historyWindow(s.checks, s.hours),
    metrics = historyWindow(s.metrics, s.hours);
  const failed = checks.filter((c) => !c.ok).length;
  const latency = checks.filter((c) => c.latency_ms != null);
  const avg = latency.length
    ? number(latency.reduce((v, c) => v + c.latency_ms, 0) / latency.length) +
      " ms"
    : "Chưa có";
  const notice = device ? `<div class="panel-body"><p class="form-help">${e(measurementHelp(device))}</p><p class="form-help">Trung bình dùng ${latency.length}/${checks.length} mẫu đã tải có độ trễ · ${checks.filter(c => c.error_code === 'TIMEOUT').length} timeout. Mẫu thiếu hoặc timeout không được thay bằng 0 ms.</p></div>` : '';
  let body = s.historyLoading
    ? '<div class="panel-body" aria-busy="true"><div class="skeleton big"></div><p class="muted">Đang tải lịch sử phép đo…</p></div>'
    : s.historyError
      ? `<div class="panel-body"><div class="notice error">${e(s.historyError)}</div><button class="button" data-action="retry-history">Thử lại</button></div>`
      : !s.selected
        ? empty(
            "Chọn thiết bị để xem lịch sử",
            "Kết quả đo và biểu đồ độ trễ được đọc trực tiếp từ Monitoring API.",
          )
        : `<div class="chart-wrap">${latencyChart(checks)}</div><div class="panel-body info-grid"><div class="info-cell"><small>Phép đo trong khoảng chọn</small><strong class="num">${checks.length}</strong></div><div class="info-cell"><small>Phép đo thất bại</small><strong class="num ${failed ? "red" : ""}">${failed}</strong></div><div class="info-cell"><small>Độ trễ trung bình ${tooltip("latency", "ICMP: RTT từ phản hồi ping. Giao thức khác: thời gian phép kiểm tra. Đơn vị ms, không phải băng thông.")}</small><strong class="num">${avg}</strong></div></div>${checks.length ? table(["Thời gian", "Kết quả", "Độ trễ (ms)", "HTTP", "Lý do / Mã lỗi"], checks.map((c) => `<tr><td class="num">${e(time(c.checked_at))}</td><td>${badge(c.ok ? "online" : "offline")}</td><td class="num">${c.latency_ms == null ? "—" : number(c.latency_ms)}</td><td class="num">${e(c.http_status ?? "—")}</td><td><span class="mono">${e(c.error_code || "—")}</span>${device?.service_type === "icmp" ? `<div class="form-help">${e(icmpSampleText(icmpStatsFor(c, metrics)))}</div>` : ""}${c.detail ? `<div class="form-help">${e(c.detail)}</div>` : ""}</td></tr>`).join(""), `Tối đa 500 phép đo gần nhất · ${metrics.length} chỉ số đã lưu trong khoảng chọn. Biểu đồ có trục thời gian thực; không điền dữ liệu thiếu.`) : empty("Chưa có phép đo trong khoảng này", "Chờ worker, chạy kiểm tra nếu đủ quyền hoặc đổi khoảng thời gian.")}`;
  return `<div class="filters"><label>Thiết bị<select id="history-device">${deviceOptions(s.selected)}</select></label><label>Khoảng thời gian<select id="history-window">${[
    [1, "1 giờ"],
    [24, "24 giờ"],
    [168, "7 ngày"],
    [0, "Toàn bộ mẫu đã tải"],
  ]
    .map(
      ([v, t]) =>
        `<option value="${v}" ${s.hours === v ? "selected" : ""}>${t}</option>`,
    )
    .join(
      "",
    )}</select></label></div>${panel("Lịch sử · " + e(latencyTitle(device)), "Dữ liệu đo thực tế · Độ trễ không phản ánh nguyên nhân gốc.", notice + body, s.selected ? '<button class="button" data-action="older-history">Tải lịch sử cũ hơn</button>' : '')}`;
}

export function reportsView() {
  const open = workspaceIncidents().filter(incidentOpen),
    recovered = workspaceIncidents().filter((i) => i.recovered_at);
  const groups = workspaceDevices()
    .map((d) => {
      const rows = workspaceIncidents().filter((i) => i.device_id === d.id);
      return `<tr><td><span class="device-name">${e(d.name)}</span></td><td>${badge(deviceState(d))}</td><td class="num">${rows.filter(incidentOpen).length}</td><td class="num">${rows.filter((i) => i.recovered_at).length}</td><td class="num">${e(time(rows[0]?.opened_at))}</td></tr>`;
    })
    .join("");
  return `<div class="notice info">Báo cáo tại ${e(time(s.updated))}. Phạm vi: phân hệ đang chọn, tối đa 500 sự cố và 500 thông báo gần nhất. Đây là ảnh chụp dữ liệu đã tải; không phải báo cáo SLA toàn kỳ.</div>${statCards(false)}${panel("Báo cáo vận hành", `${open.length} sự cố đang mở · ${recovered.length} đã phục hồi trong tập dữ liệu.`, groups ? table(["Thiết bị", "Trạng thái hiện tại", "Đang mở", "Đã phục hồi", "Sự cố gần nhất"], groups) : empty("Chưa có dữ liệu báo cáo", "Thêm thiết bị để bắt đầu ghi nhận kết quả đo."), '<button class="button primary" data-action="export" ' + (!workspaceDevices().length ? "disabled" : "") + ">↓ Xuất CSV</button>")}${panel("Kết quả gửi thông báo", "Tổng hợp trạng thái lưu bởi worker thông báo.", `<div class="panel-body info-grid">${["sent", "pending", "failed"].map((status) => `<div class="info-cell"><small>${badge(status)}</small><strong class="num">${s.notifications.filter((n) => n.status === status && (!s.targetCategory || n.target_category === s.targetCategory)).length}</strong></div>`).join("")}</div>`)}`;
}
