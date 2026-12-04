import { escapeHTML as e, number, formatTime } from "./core.mjs";

export function latencyChart(checks, compact = false) {
  const rows = [...checks].sort(
    (a, b) => Date.parse(a.checked_at) - Date.parse(b.checked_at),
  );
  const valid = rows.filter(
    (c) => c.latency_ms != null && Number.isFinite(c.latency_ms),
  );
  if (!valid.length)
    return `<div class="empty"><h3>Chưa có dữ liệu độ trễ</h3><p>${rows.length} lượt đã tải · ${rows.filter(c => c.error_code === 'TIMEOUT').length} timeout. Mẫu không có độ trễ không được vẽ thành 0 ms.</p></div>`;
  const sorted = valid.map((c) => c.latency_ms).sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  const median = sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
  const p95 = sorted[Math.ceil(sorted.length * 0.95) - 1];
  const failed = rows.filter((c) => c.ok === false).length;
  const last = valid.at(-1);

  const w = 720,
    h = compact ? 186 : 224,
    left = 50,
    right = 16,
    top = 16,
    bottom = 32;
  const min = Date.parse(rows[0].checked_at),
    max = Date.parse(rows.at(-1).checked_at);
  const peak = Math.max(1, ...valid.map((x) => x.latency_ms)) * 1.15;
  const x = (t) =>
    max === min
      ? (left + w - right) / 2
      : left + ((Date.parse(t) - min) / (max - min)) * (w - left - right);
  const y = (v) => h - bottom - (v / peak) * (h - top - bottom);

  let grid = "";
  for (let i = 0; i < 4; i++) {
    const value = (peak * i) / 3;
    grid += `<line x1="${left}" x2="${w - right}" y1="${y(value)}" y2="${y(value)}"/><text x="${left - 8}" y="${y(value) + 4}" text-anchor="end">${number(value)}</text>`;
  }

  // Missing measurements break the line instead of being presented as successful samples.
  const segments = [];
  let segment = [];
  for (const row of rows) {
    if (row.latency_ms == null || !Number.isFinite(row.latency_ms)) {
      if (segment.length) segments.push(segment);
      segment = [];
    } else segment.push(`${x(row.checked_at)},${y(row.latency_ms)}`);
  }
  if (segment.length) segments.push(segment);

  const points = valid
    .map(
      (c) =>
        `<circle cx="${x(c.checked_at)}" cy="${y(c.latency_ms)}" r="${compact ? 2.5 : 3}"><title>${e(formatTime(c.checked_at))} · ${number(c.latency_ms)} ms · ${c.ok === true ? "Thành công" : c.ok === false ? "Thất bại" : "Chỉ số độ trễ"}</title></circle>`,
    )
    .join("");

  return `<div class="chart-meta"><strong class="num">${number(last.latency_ms)} ms</strong><span>lần đo có độ trễ gần nhất · ${e(formatTime(last.checked_at))}</span></div><svg class="chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="Độ trễ tính bằng mili giây theo thời gian. Bảng kết quả chi tiết nằm bên dưới."><text x="${left}" y="11">ms</text>${grid}${segments.map((s) => `<polyline points="${s.join(" ")}"/>`).join("")}${points}<text x="${left}" y="${h - 8}">${e(new Date(min).toLocaleTimeString("vi-VN"))}</text><text x="${w - right}" y="${h - 8}" text-anchor="end">${e(new Date(max).toLocaleTimeString("vi-VN"))}</text></svg><div class="chart-detail"><div>Trung vị<b class="num">${number(median)} ms</b></div><div>P95 độ trễ<b class="num">${number(p95)} ms</b></div><div>Phép đo lỗi<b class="num ${failed ? "red" : ""}">${failed} / ${rows.length}</b></div></div><div class="chart-legend"><span>● Độ trễ đo được · ${valid.length} mẫu</span><span>${e(formatTime(rows[0].checked_at))} → ${e(formatTime(rows.at(-1).checked_at))}</span></div><p class="form-help">${valid.length}/${rows.length} mẫu có độ trễ · ${rows.filter(c => c.error_code === "TIMEOUT").length} timeout. Thống kê bỏ qua giá trị thiếu; không thay bằng 0 ms.</p>`;
}
