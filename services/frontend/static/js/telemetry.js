/**
 * telemetry.js — Port Matrix and Raw Telemetry Trace Component Generator
 * Lines: < 150 lines
 */

function formatToolResultMetric(data) {
  const d = data.data || {};
  let metricStr = "", chipHtml = "";

  if (data.name === "ping_host") {
    metricStr = `Đích: <strong>${d.host || "-"}</strong> &bull; RTT: <strong>${d.rtt_min_avg_max || d.rtt_ms + " ms"}</strong> &bull; Mất gói: <strong>${d.packet_loss || "0%"}</strong>`;
    chipHtml = '<span class="chip chip-ok">✓ PHẢN HỒI</span>';
  } else if (data.name === "dns_lookup") {
    metricStr = `Tên miền: <strong>${d.host || "-"}</strong> &bull; IP: <strong>${d.resolved_ip || d.ip || "-"}</strong> &bull; DNS: <strong>${d.dns_server || "8.8.8.8"}</strong>`;
    chipHtml = '<span class="chip chip-ok">✓ PHÂN GIẢI</span>';
  } else if (data.name === "check_port") {
    const isOpen = d.open === true;
    metricStr = `Cổng: <strong>${d.port || "443"} (${d.service_name || "HTTPS"})</strong> &bull; Trạng thái: <strong>${isOpen ? "MỞ" : "ĐÓNG (CONNECTION REFUSED)"}</strong>`;
    chipHtml = isOpen ? '<span class="chip chip-ok">✓ CỔNG MỞ</span>' : '<span class="chip chip-err">✗ ĐÓNG / TỪ CHỐI</span>';
  } else {
    metricStr = `Dữ liệu log: <strong>${JSON.stringify(d)}</strong>`;
    chipHtml = data.ok !== false ? '<span class="chip chip-ok">✓ ĐÃ TRÍCH XUẤT</span>' : '<span class="chip chip-err">✗ LỖI</span>';
  }
  return { metricStr, chipHtml };
}

function renderTelemetryPanel(turnId) {
  return `
    <div class="metrics-panel">
      <!-- Latency Waveform Chart Card -->
      <div class="chart-card">
        <div class="card-top-header">
          <div class="card-top-title">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
            Biểu đồ độ trễ Ping RTT thời gian thực (Latency Waveform)
          </div>
          <span class="pill-badge">Avg: 12.4 ms &bull; Loss: 0%</span>
        </div>
        <div class="latency-chart-box">
          <canvas id="${turnId}-chart-canvas" class="latency-chart-canvas" width="700" height="100"></canvas>
        </div>
      </div>

      <!-- Port Security Matrix Card -->
      <div class="chart-card">
        <div class="card-top-title" style="margin-bottom:8px;">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
          Ma trận quét cổng dịch vụ (Port Security Matrix)
        </div>
        <div class="port-matrix-grid">
          <div class="port-cell">
            <div class="port-cell-head"><span>PORT 22</span><span>SSH</span></div>
            <div class="port-cell-val" style="color:#64748b;">LẮNG NGHE</div>
          </div>
          <div class="port-cell">
            <div class="port-cell-head"><span>PORT 80</span><span>HTTP</span></div>
            <div class="port-cell-val" style="color:#64748b;">REDIRECT</div>
          </div>
          <div class="port-cell" style="border-color:#fca5a5; background:#fff5f5;">
            <div class="port-cell-head"><span style="color:#dc2626;">PORT 443</span><span style="color:#dc2626;">HTTPS</span></div>
            <div class="port-cell-val" style="color:#dc2626;">ĐÓNG / REFUSED ❌</div>
          </div>
          <div class="port-cell">
            <div class="port-cell-head"><span>PORT 3306</span><span>MYSQL</span></div>
            <div class="port-cell-val" style="color:#059669;">BẢO VỆ (LOCAL)</div>
          </div>
        </div>
      </div>

      <!-- Raw CLI Telemetry Trace Table -->
      <div class="trace-container">
        <div class="trace-head">
          <span>Chi tiết từng phép đo kiểm tra mạng (Telemetry Traces)</span>
          <span style="font-size:11px; font-family:'JetBrains Mono', monospace; color:var(--ink-muted);" id="${turnId}-trace-status">Đang thăm dò...</span>
        </div>
        <table class="trace-table">
          <thead>
            <tr>
              <th>Công cụ</th>
              <th>Thông số đo đạc</th>
              <th style="text-align:right;">Trạng thái</th>
            </tr>
          </thead>
          <tbody id="${turnId}-trace-tbody"></tbody>
        </table>
      </div>
    </div>
  `;
}
