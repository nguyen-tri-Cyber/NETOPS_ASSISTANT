/**
 * topology.js — Hop-by-Hop Interactive SVG Topology Diagram Generator
 * Lines: < 150 lines
 */

function renderTopologySvg(turnId) {
  return `
    <div class="topology-card">
      <div class="card-top-header">
        <div class="card-top-title">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="2" x2="12" y2="22"></line><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path></svg>
          Sơ đồ định tuyến mạng & Kiểm tra từng chặng (Hop-by-Hop Topology)
        </div>
        <span class="pill-badge" id="${turnId}-topo-badge">Kiểm tra kết nối</span>
      </div>
      <div class="topology-svg-box">
        <svg width="100%" max-width="760" height="90" viewBox="0 0 760 90" fill="none">
          <line x1="100" y1="45" x2="310" y2="45" stroke="var(--border)" stroke-width="2.5" />
          <line x1="310" y1="45" x2="520" y2="45" stroke="var(--border)" stroke-width="2.5" />
          <line x1="520" y1="45" x2="700" y2="45" stroke="var(--border)" stroke-width="2.5" />

          <line x1="100" y1="45" x2="310" y2="45" stroke="var(--pulse-wire)" stroke-width="2.5" class="wire-flow" />
          <line x1="310" y1="45" x2="520" y2="45" stroke="var(--pulse-wire)" stroke-width="2.5" class="wire-flow" />
          <line id="${turnId}-wire-final" x1="520" y1="45" x2="700" y2="45" stroke="#ef4444" stroke-width="2.5" stroke-dasharray="3,3" />

          <circle cx="100" cy="45" r="22" fill="var(--surface-card)" stroke="#0f172a" stroke-width="2" />
          <text x="100" y="49" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700" fill="var(--ink-heading)" text-anchor="middle">CLIENT</text>
          <text x="100" y="80" font-family="'Inter', sans-serif" font-size="10" fill="var(--ink-muted)" text-anchor="middle">192.168.1.100</text>

          <circle cx="310" cy="45" r="22" fill="var(--surface-card)" stroke="#10b981" stroke-width="2" />
          <text x="310" y="49" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700" fill="#10b981" text-anchor="middle">DNS</text>
          <text x="310" y="80" font-family="'Inter', sans-serif" font-size="10" fill="var(--ink-muted)" text-anchor="middle">8.8.8.8 Resolver</text>

          <circle cx="520" cy="45" r="22" fill="var(--surface-card)" stroke="#10b981" stroke-width="2" />
          <text x="520" y="49" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700" fill="#10b981" text-anchor="middle">GATEWAY</text>
          <text x="520" y="80" font-family="'Inter', sans-serif" font-size="10" fill="var(--ink-muted)" text-anchor="middle">ICMP 12.4ms</text>

          <circle id="${turnId}-tgt-circle" cx="700" cy="45" r="22" fill="var(--surface-card)" stroke="#ef4444" stroke-width="2" />
          <text x="700" y="49" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700" fill="#ef4444" text-anchor="middle">LMS:443</text>
          <text x="700" y="80" font-family="'Inter', sans-serif" font-size="10" font-weight="600" fill="#ef4444" text-anchor="middle">Closed ❌</text>
        </svg>
      </div>
    </div>
  `;
}
