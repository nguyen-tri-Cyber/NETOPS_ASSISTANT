import { state as s, canAdmin, canOperate } from "./state.js";
import {
  escapeHTML as e,
  badge,
  deviceState,
  networkSummary,
  filterDevices,
  empty,
  panel,
  table,
  actionButton as btn,
  formatTime as time,
  number,
  tooltip,
  historyWindow,
} from "./core.mjs";
import { latencyChart } from "./chart.js";

export function setupView() {
  const connected = s.connected;
  return `<section class="panel onboarding"><div class="onboarding-intro"><p class="eyebrow">BẮT ĐẦU VỚI NETOPS</p><h2>${connected ? "Thêm thiết bị đầu tiên của bạn" : "Một nơi để hiểu toàn bộ mạng"}</h2><p>${connected ? "Khai báo thiết bị thuộc phạm vi được phép. Worker sẽ tự lên lịch đo, lưu lịch sử và theo dõi sự cố." : "Kết nối Monitoring API để xem tình trạng mạng, lịch sử và sự cố từ dữ liệu đã lưu trong PostgreSQL."}</p><button class="button primary" data-action="${connected && canAdmin() ? "add" : "connect"}">${connected && canAdmin() ? "＋ Thêm thiết bị đầu tiên" : connected ? "Đổi phiên kết nối" : "Kết nối hệ thống"} <span aria-hidden="true">→</span></button></div><div class="steps"><div class="step"><span class="step-number">1</span><div><strong>Kết nối bằng API token</strong><p>Vai trò Admin, Operator hoặc Viewer được xác nhận từ backend. Token chỉ giữ trong bộ nhớ tab.</p></div></div><div class="step"><span class="step-number">2</span><div><strong>Khai báo và cấp phép thiết bị</strong><p>Admin thêm địa chỉ, dịch vụ và chu kỳ. Chỉ kiểm tra thiết bị trong dải mạng được phép.</p></div></div><div class="step"><span class="step-number">3</span><div><strong>Theo dõi · Phân tích · Xử lý</strong><p>Đọc kết quả đo đầu tiên, theo dõi sự cố và mở AI để phân tích bằng chứng.</p></div></div></div></section>${connected && !canAdmin() ? '<div class="notice info">Phiên của bạn chỉ có quyền ' + e(s.role) + ". Liên hệ Admin để thêm thiết bị.</div>" : ""}`;
}

export function statCards() {
  const n = networkSummary(s.devices),
    open = s.incidents.filter((i) => !i.recovered_at);
  return `<div class="stats">${[
    [
      "Thiết bị đã khai báo",
      n.total,
      `${n.disabled} tạm dừng · ${n.unauthorized} chưa cấp phép`,
      "▤",
      "",
    ],
    ["Đang trực tuyến", n.online, "Theo trạng thái phép đo gần nhất", "↗", ""],
    [
      "Mất kết nối",
      n.offline,
      `${n.unknown} thiết bị chưa có phép đo`,
      "↘",
      "negative",
    ],
    [
      "Sự cố đang mở",
      open.length,
      `${open.filter((i) => !i.acknowledged_at).length} chưa xác nhận · 500 sự cố gần nhất`,
      "!",
      "negative",
    ],
  ]
    .map(
      ([label, value, note, symbol, cls]) =>
        `<div class="stat ${cls}"><div class="stat-label">${label}<span class="stat-symbol" aria-hidden="true">${symbol}</span></div><div class="stat-number">${number(value)}</div><p class="stat-note">${e(note)}</p></div>`,
    )
    .join("")}</div>`;
}

export function overviewView() {
  if (!s.devices.length) return statCards() + setupView();
  const n = networkSummary(s.devices),
    open = s.incidents.filter((i) => !i.recovered_at),
    needs = open.filter((i) => !i.acknowledged_at);
  const uncertain = n.unknown + n.disabled + n.unauthorized;
  const health = n.offline
    ? `${n.offline} thiết bị đang mất kết nối`
    : uncertain
      ? `${uncertain} thiết bị cần kiểm tra cấu hình hoặc chờ phép đo`
      : "Các thiết bị có phép đo đều đang trực tuyến";
  const priority = [...open]
    .sort(
      (a, b) =>
        Number(!!a.acknowledged_at) - Number(!!b.acknowledged_at) ||
        Number(b.severity === "critical") - Number(a.severity === "critical"),
    )
    .slice(0, 5)
    .map((i) => {
      const d = s.devices.find((d) => d.id === i.device_id);
      return `<li>${badge(i.severity)}<div class="grow"><strong>${e(d?.name || "Thiết bị #" + i.device_id)}</strong><p>#${i.id} · ${e(time(i.opened_at))} · ${i.acknowledged_at ? "Đã xác nhận" : "Chưa xác nhận"}</p></div>${btn("incident", i.id, "Phân tích →")}</li>`;
    })
    .join("");
  const bars = ["online", "offline", "unknown", "disabled", "unauthorized"]
    .map(
      (status) =>
        `<div><div class="bar-label"><span>${badge(status)}</span><strong>${n[status]} / ${n.total}</strong></div><div class="bar-track"><div class="bar-fill ${status}" style="width:${(n[status] / n.total) * 100}%"></div></div></div>`,
    )
    .join("");
  return `<div class="health-strip ${n.offline ? "danger" : uncertain ? "warning" : ""}"><div><div class="health-title">${e(health)}</div><p>${needs.length} sự cố cần xác nhận · ${s.refreshSeconds ? "Tự cập nhật mỗi " + s.refreshSeconds + " giây" : "Cập nhật thủ công"} · ${e(s.mode === "lab" ? "Môi trường Lab" : "Dữ liệu vận hành")}</p></div><a class="button small" href="#monitoring">Xem giám sát →</a></div>${statCards()}<div class="section-grid">${panel("Sự cố cần chú ý", "Ưu tiên kiểm tra bằng chứng trước khi kết luận nguyên nhân.", priority ? `<ul class="mini-list">${priority}</ul>` : empty("Chưa có sự cố đang mở", "Các sự cố sẽ xuất hiện tại đây khi backend ghi nhận chuỗi phép đo thất bại."), '<a class="link-button" href="#incidents">Tất cả sự cố →</a>')}${panel("Phân bố trạng thái thiết bị", "Trạng thái gần nhất được lưu bởi hệ thống monitoring.", `<div class="metric-bars">${bars}</div>`)}</div><div style="margin-top:20px">${panel("Thiết bị gần đây", "Theo danh sách thiết bị đã khai báo.", deviceTable(s.devices.slice(-5).reverse(), false), '<a class="link-button" href="#devices">Quản lý thiết bị →</a>')}</div>`;
}

function deviceTable(devices, full = true) {
  const rows = devices
    .map(
      (d) =>
        `<tr><td><span class="device-name">${e(d.name)}</span><small>#${d.id} · ${e(d.host)}</small></td><td><span class="mono">${e(d.service_type.toUpperCase())}${d.port ? ":" + d.port : ""}</span></td><td>${badge(deviceState(d))}</td><td>${e(time(d.next_check_at))}</td><td><div class="row-actions">${btn("history", d.id, "Lịch sử")}${btn("evidence", d.id, "Bằng chứng")}${full && canOperate() ? btn("check", d.id, "Kiểm tra", !d.enabled || !d.authorized ? 'disabled title="Cần bật và cấp phép thiết bị"' : "") : ""}${full && canAdmin() ? btn("edit", d.id, "Sửa") + btn("delete", d.id, "Xóa") : ""}</div></td></tr>`,
    )
    .join("");
  return table(
    [
      "Thiết bị / Địa chỉ",
      "Dịch vụ",
      "Trạng thái",
      "Lần kiểm tra tiếp theo",
      "Thao tác",
    ],
    rows,
  );
}
export function devicesView() {
  if (!s.devices.length) return setupView();
  const rows = filterDevices(s.devices, s.query, s.deviceStatus);
  return `<div class="filters"><label>Tìm thiết bị<input id="device-query" type="search" placeholder="Tên, địa chỉ hoặc dịch vụ…" value="${e(s.query)}"></label><label>Trạng thái<select id="device-status"><option value="">Tất cả trạng thái</option>${["online", "offline", "unknown", "disabled", "unauthorized"].map((x) => `<option value="${x}" ${s.deviceStatus === x ? "selected" : ""}>${{ online: "Trực tuyến", offline: "Mất kết nối", unknown: "Chưa đo", disabled: "Tạm dừng", unauthorized: "Chưa cấp phép" }[x]}</option>`).join("")}</select></label></div>${panel("Danh sách thiết bị", `${rows.length} / ${s.devices.length} thiết bị · ${canAdmin() ? "Bạn có quyền quản lý cấu hình." : canOperate() ? "Bạn có quyền chạy kiểm tra." : "Phiên chỉ đọc."}`, rows.length ? deviceTable(rows) : empty("Không có thiết bị phù hợp", "Thử tìm bằng tên khác hoặc bỏ bộ lọc.", '<button class="button" data-action="clear-device-filter">Xóa bộ lọc</button>'))}`;
}

export function deviceOptions(selected = "", placeholder = "Chọn thiết bị") {
  return `<option value="">${placeholder}</option>${s.devices.map((d) => `<option value="${d.id}" ${String(d.id) === String(selected) ? "selected" : ""}>${e(d.name)} · ${e(d.service_type.toUpperCase())}</option>`).join("")}`;
}
export function monitoringView() {
  if (!s.devices.length) return setupView();
  const checks = historyWindow(s.checks, s.hours),
    metrics = historyWindow(s.metrics, s.hours);
  const failed = checks.filter((c) => !c.ok).length;
  const latency = checks.filter((c) => c.latency_ms != null);
  const avg = latency.length
    ? number(latency.reduce((v, c) => v + c.latency_ms, 0) / latency.length) +
      " ms"
    : "Chưa có";
  let body = s.historyLoading
    ? '<div class="panel-body" aria-busy="true"><div class="skeleton big"></div><p class="muted">Đang tải lịch sử phép đo…</p></div>'
    : s.historyError
      ? `<div class="panel-body"><div class="notice error">${e(s.historyError)}</div><button class="button" data-action="retry-history">Thử lại</button></div>`
      : !s.selected
        ? empty(
            "Chọn thiết bị để xem lịch sử",
            "Kết quả đo và biểu đồ độ trễ được đọc trực tiếp từ Monitoring API.",
          )
        : `<div class="chart-wrap">${latencyChart(checks)}</div><div class="panel-body info-grid"><div class="info-cell"><small>Phép đo trong khoảng chọn</small><strong>${checks.length}</strong></div><div class="info-cell"><small>Phép đo thất bại</small><strong>${failed}</strong></div><div class="info-cell"><small>Độ trễ trung bình ${tooltip("latency", "Thời gian hoàn thành một phép kiểm tra mạng, tính bằng mili giây. Không phải băng thông.")}</small><strong>${avg}</strong></div></div>${checks.length ? table(["Thời gian", "Kết quả", "Độ trễ (ms)", "HTTP", "Mã lỗi"], checks.map((c) => `<tr><td>${e(time(c.checked_at))}</td><td>${badge(c.ok ? "online" : "offline")}</td><td>${c.latency_ms == null ? "—" : number(c.latency_ms)}</td><td>${e(c.http_status ?? "—")}</td><td class="mono">${e(c.error_code || "—")}</td></tr>`).join(""), `Tối đa 500 phép đo gần nhất · ${metrics.length} chỉ số đã lưu trong khoảng chọn. Biểu đồ có trục thời gian thực; không điền dữ liệu thiếu.`) : empty("Chưa có phép đo trong khoảng này", "Chờ worker, chạy kiểm tra nếu đủ quyền hoặc đổi khoảng thời gian.")}`;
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
    )}</select></label></div>${panel("Lịch sử độ trễ", "Dữ liệu đo thực tế · Độ trễ không phản ánh nguyên nhân gốc.", body)}`;
}

export function reportsView() {
  const open = s.incidents.filter((i) => !i.recovered_at),
    recovered = s.incidents.filter((i) => i.recovered_at);
  const groups = s.devices
    .map((d) => {
      const rows = s.incidents.filter((i) => i.device_id === d.id);
      return `<tr><td>${e(d.name)}</td><td>${badge(deviceState(d))}</td><td>${rows.filter((i) => !i.recovered_at).length}</td><td>${rows.filter((i) => i.recovered_at).length}</td><td>${e(time(rows[0]?.opened_at))}</td></tr>`;
    })
    .join("");
  return `<div class="notice info">Báo cáo tại ${e(time(s.updated))}. Phạm vi: toàn bộ thiết bị, tối đa 500 sự cố và 500 thông báo gần nhất. Đây là ảnh chụp dữ liệu đã tải; không phải báo cáo SLA toàn kỳ.</div>${statCards()}${panel("Báo cáo vận hành", `${open.length} sự cố đang mở · ${recovered.length} đã phục hồi trong tập dữ liệu.`, groups ? table(["Thiết bị", "Trạng thái hiện tại", "Đang mở", "Đã phục hồi", "Sự cố gần nhất"], groups) : empty("Chưa có dữ liệu báo cáo", "Thêm thiết bị để bắt đầu ghi nhận kết quả đo."), '<button class="button" data-action="export" ' + (!s.devices.length ? "disabled" : "") + ">↓ Xuất CSV</button>")}${panel("Kết quả gửi thông báo", "Tổng hợp trạng thái lưu bởi worker thông báo.", `<div class="panel-body info-grid">${["sent", "pending", "failed"].map((status) => `<div class="info-cell"><small>${badge(status)}</small><strong>${s.notifications.filter((n) => n.status === status).length}</strong></div>`).join("")}</div>`)}`;
}
