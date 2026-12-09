export const escapeHTML = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
export function renderMarkdown(value) {
  const inline = (text) =>
    escapeHTML(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
  return String(value ?? "")
    .trim()
    .split(/\n\s*\n/)
    .filter(Boolean)
    .map((block) => {
      const lines = block.split("\n");
      const heading = lines.length === 1 && lines[0].match(/^#{1,3}\s+(.+)$/);
      if (heading) return `<h3>${inline(heading[1])}</h3>`;
      if (lines.every((line) => /^\s*[-*]\s+/.test(line)))
        return `<ul>${lines.map((line) => `<li>${inline(line.replace(/^\s*[-*]\s+/, ""))}</li>`).join("")}</ul>`;
      if (lines.every((line) => /^\s*\d+[.)]\s+/.test(line)))
        return `<ol>${lines.map((line) => `<li>${inline(line.replace(/^\s*\d+[.)]\s+/, ""))}</li>`).join("")}</ol>`;
      return `<p>${lines.map(inline).join("<br>")}</p>`;
    })
    .join("");
}

const iconPaths = {
  overview:
    '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  devices:
    '<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M11 6.5h6M11 17.5h6"/>',
  monitoring: '<path d="M3 3v18h18M5 14l4-5 4 4 7-8"/>',
  incidents: '<path d="M12 3 2 20h20L12 3ZM12 9v5M12 17h.01"/>',
  ai: '<path d="M12 2v3m0 14v3M2 12h3m14 0h3M7 7l-2-2m12 12 2 2M17 7l2-2M7 17l-2 2"/><path d="M12 6c.8 3.5 2.5 5.2 6 6-3.5.8-5.2 2.5-6 6-.8-3.5-2.5-5.2-6-6 3.5-.8 5.2-2.5 6-6Z"/>',
  notifications:
    '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4"/>',
  reports: '<path d="M6 3h9l4 4v14H6zM14 3v5h5M9 12h7m-7 4h7"/>',
  settings:
    '<circle cx="12" cy="12" r="3"/><path d="m9 3-1 3-3 1-2 4 2 2v4l4 3 3-2 3 2 4-3v-4l2-2-2-4-3-1-1-3z"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  web: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-5 5-5 13 0 18m0-18c5 5 5 13 0 18"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
};
export const icon = (name, cls = "ic") =>
  `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${iconPaths[name] || iconPaths.devices}</svg>`;

export const formatTime = (value) =>
  value ? new Date(value).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour12: false }) + " (UTC+7)" : "Chưa có";
export const durationSince = (iso, now = Date.now()) => {
  const sec = Math.max(0, Math.floor((now - Date.parse(iso)) / 1000));
  if (!Number.isFinite(sec)) return "—";
  if (sec >= 3600)
    return `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`;
  if (sec >= 60) return `${Math.floor(sec / 60)}m ${sec % 60}s`;
  return `${sec}s`;
};
export const number = (value) =>
  Number(value).toLocaleString("vi-VN", { maximumFractionDigits: 2 });
export const deviceState = (d) =>
  !d.authorized ? "unauthorized" : !d.enabled ? "disabled" : d.status;
export const deviceKindIcon = (serviceType) =>
  ["http", "https", "tls", "dns"].includes(String(serviceType).toLowerCase())
    ? "web"
    : "devices";
export const labels = {
  online: "Trực tuyến",
  offline: "Phép đo không đạt",
  unknown: "Chưa có phép đo",
  disabled: "Tạm dừng",
  unauthorized: "Chưa cấp phép",
  critical: "Nghiêm trọng",
  warning: "Cảnh báo",
  recovered: "Đã phục hồi",
  superseded: "Đã thay đổi định danh",
  cancelled: "Đã hủy",
  open: "Đang mở",
  acknowledged: "Đã xác nhận",
  pending: "Chờ gửi",
  sent: "Đã gửi",
  failed: "Gửi thất bại",
  sending: "Đang gửi",
  opened: "Phát sinh sự cố",
  admin: "Admin",
  operator: "Operator",
  viewer: "Viewer",
  production: "Vận hành thực tế",
  lab: "Môi trường Lab",
};
export const badge = (status) =>
  `<span class="status-badge ${escapeHTML(status)}">${escapeHTML(labels[status] || status || "Chưa rõ")}</span>`;
export const tooltip = (term, text) =>
  `<span class="tooltip"><button class="tooltip-button" type="button" aria-label="Giải thích ${escapeHTML(term)}" aria-describedby="tip-${term}">?</button><span class="tooltip-text" role="tooltip" id="tip-${term}">${escapeHTML(text)}</span></span>`;
export const empty = (title, description, action = "") =>
  `<div class="empty"><span class="empty-icon" aria-hidden="true">◎</span><h2>${escapeHTML(title)}</h2><p>${escapeHTML(description)}</p>${action}</div>`;
export const panel = (title, subtitle, body, action = "", foot = "") =>
  `<section class="panel"><div class="panel-header"><div><h2>${title}</h2>${subtitle ? `<p>${subtitle}</p>` : ""}</div>${action}</div>${body}${foot ? `<div class="panel-foot">${foot}</div>` : ""}</section>`;
export const table = (headers, body, note = "") =>
  `<div class="table-wrap" tabindex="0"><table><thead><tr>${headers.map((x) => `<th scope="col">${x}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>${note ? `<p class="table-note">${note}</p>` : ""}`;
export const actionButton = (action, id, label, extra = "") =>
  `<button class="button small" data-action="${action}" data-id="${id}" ${extra}>${label}</button>`;

export function networkSummary(devices) {
  const summary = {
    total: devices.length,
    online: 0,
    offline: 0,
    unknown: 0,
    disabled: 0,
    unauthorized: 0,
  };
  for (const device of devices)
    summary[deviceState(device) in summary ? deviceState(device) : "unknown"]++;
  return summary;
}
export function filterDevices(devices, query = "", status = "", service = "") {
  const q = query.trim().toLocaleLowerCase("vi");
  return devices.filter(
    (d) =>
      (!status || deviceState(d) === status) &&
      (!service || d.service_type === service) &&
      `${d.name} ${d.host} ${d.service_type}`
        .toLocaleLowerCase("vi")
        .includes(q),
  );
}
export const incidentOpen = incident => !incident.recovered_at && !incident.superseded_at;

export function incidentState(incident) {
  if (incident.superseded_at) return 'superseded';
  if (incident.recovered_at) return 'recovered';
  return incident.acknowledged_at ? 'acknowledged' : 'open';
}

export function filterIncidents(rows, status = "", device = "") {
  return rows.filter(
    (i) =>
      (!device || String(i.device_id) === device) &&
      (!status || (status === "open" ? incidentOpen(i) :
        incidentState(i) === (status === "unacknowledged" ? "open" : status))),
  );
}
export function historyWindow(rows, hours, now = Date.now()) {
  return rows.filter(
    (row) =>
      !hours ||
      Date.parse(row.checked_at || row.measured_at) >= now - hours * 3600000,
  );
}
export function csvCell(value) {
  let text = String(value ?? "");
  if (/^[\s]*[=+@\-\t\r]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}

/** Incremental UTF-8 SSE framing; a CR and LF may arrive in separate chunks. */
export class SSEParser {
  constructor(onEvent) {
    this.onEvent = onEvent;
    this.decoder = new TextDecoder();
    this.buffer = "";
  }
  push(bytes) {
    this.buffer += this.decoder.decode(bytes, { stream: true });
    this.drain();
  }
  drain() {
    let match;
    while ((match = /\r?\n\r?\n/.exec(this.buffer))) {
      const frame = this.buffer.slice(0, match.index);
      this.buffer = this.buffer.slice(match.index + match[0].length);
      let event = "message";
      const data = [];
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        if (line.startsWith("data:"))
          data.push(line.slice(5).replace(/^ /, ""));
      }
      if (data.length) this.onEvent(event, JSON.parse(data.join("\n")));
    }
  }
  finish() {
    this.buffer += this.decoder.decode();
    this.drain();
  }
}
