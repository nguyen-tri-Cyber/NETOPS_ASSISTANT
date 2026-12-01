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
export const formatTime = (value) =>
  value ? new Date(value).toLocaleString("vi-VN") : "Chưa có";
export const number = (value) =>
  Number(value).toLocaleString("vi-VN", { maximumFractionDigits: 2 });
export const deviceState = (d) =>
  !d.authorized ? "unauthorized" : !d.enabled ? "disabled" : d.status;
export const labels = {
  online: "Trực tuyến",
  offline: "Mất kết nối",
  unknown: "Chưa có phép đo",
  disabled: "Tạm dừng",
  unauthorized: "Chưa cấp phép",
  critical: "Nghiêm trọng",
  warning: "Cảnh báo",
  recovered: "Đã phục hồi",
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
export const panel = (title, subtitle, body, action = "") =>
  `<section class="panel"><div class="panel-header"><div><h2>${title}</h2>${subtitle ? `<p>${subtitle}</p>` : ""}</div>${action}</div>${body}</section>`;
export const table = (headers, body, note = "") =>
  `<div class="table-wrap"><table><thead><tr>${headers.map((x) => `<th scope="col">${x}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>${note ? `<p class="table-note">${note}</p>` : ""}`;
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
export function filterDevices(devices, query = "", status = "") {
  const q = query.trim().toLocaleLowerCase("vi");
  return devices.filter(
    (d) =>
      (!status || deviceState(d) === status) &&
      `${d.name} ${d.host} ${d.service_type}`
        .toLocaleLowerCase("vi")
        .includes(q),
  );
}
export function filterIncidents(rows, status = "", device = "") {
  return rows.filter(
    (i) =>
      (!device || String(i.device_id) === device) &&
      (!status ||
        (status === "recovered"
          ? !!i.recovered_at
          : status === "open"
            ? !i.recovered_at
            : status === "acknowledged"
              ? !i.recovered_at && !!i.acknowledged_at
              : !i.recovered_at && !i.acknowledged_at)),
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
