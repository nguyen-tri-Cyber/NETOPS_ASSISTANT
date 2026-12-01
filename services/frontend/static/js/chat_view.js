/**
 * chat_view.js — Assistant Turn View Components & Formatter
 * Lines: < 150 lines
 */

function escapeHtml(str) {
  if (!str) return '';
  return String(str).replace(/[&<>"']/g, s => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[s]);
}

function parseMarkdownClean(text) {
  return escapeHtml(text)
    .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\n\n/g, '<br><br>')
    .replace(/\n- /g, '<br>&bull; ');
}

function renderScenarioCards() {
  return `
    <h2 class="section-title">Kịch bản chẩn đoán sự cố mạng</h2>
    <p class="section-subtitle">Chọn một phân hệ kiểm tra nhanh (Lab thật loopback hoặc Mock) hoặc nhập mô tả sự cố bên dưới.</p>
    
    <div class="cards-grid">
      <div class="scenario-card" onclick="runAsk('Ping 127.0.0.1')">
        <svg class="scenario-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="2" width="20" height="8" rx="2" ry="2"></rect><rect x="2" y="14" width="20" height="8" rx="2" ry="2"></rect><line x1="6" y1="6" x2="6.01" y2="6"></line><line x1="6" y1="18" x2="6.01" y2="18"></line></svg>
        <div class="scenario-title">Kiểm tra kết nối Lab (Ping 127.0.0.1)</div>
        <div class="scenario-desc">Gửi ICMP Echo thật tới địa chỉ loopback được cấp phép và đo độ trễ RTT thực tế.</div>
      </div>

      <div class="scenario-card" onclick="runAsk('Kiểm tra cổng 8002 trên 127.0.0.1')">
        <svg class="scenario-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
        <div class="scenario-title">Kiểm tra cổng dịch vụ TCP (Port 8002)</div>
        <div class="scenario-desc">Kiểm tra trạng thái cổng TCP thật trên 127.0.0.1 (phân biệt open / closed / timeout).</div>
      </div>
    </div>

    <h2 class="section-title" style="margin-top: 32px;">Hạ tầng mạng & Nhật ký hệ thống</h2>
    <p class="section-subtitle">Phân giải tên miền và tóm tắt lỗi từ nhật ký lab qua MCP Server.</p>
    
    <div class="cards-grid">
      <div class="scenario-card" onclick="runAsk('Kiểm tra DNS localhost')">
        <svg class="scenario-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="2" y1="12" x2="22" y2="12"></line><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1 4-10z"></path></svg>
        <div class="scenario-title">Phân giải tên miền nội bộ (DNS localhost)</div>
        <div class="scenario-desc">Truy vấn bản ghi IPv4/IPv6 cho hostname trong phạm vi allowlist của phòng Lab.</div>
      </div>

      <div class="scenario-card" onclick="runAsk('Hãy đọc log sample và tóm tắt các lỗi chính')">
        <svg class="scenario-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 17 10 11 4 5"></polyline><line x1="12" y1="19" x2="20" y2="19"></line></svg>
        <div class="scenario-title">Nhật ký sự cố & Log Lab (read_log sample)</div>
        <div class="scenario-desc">Đọc tệp log lab được phép (chặn traversal, giới hạn dung lượng, tự động che bí mật).</div>
      </div>
    </div>
  `;
}

function renderTurnHeader(turnId, currentTab) {
  return `
    <div class="turn-header-row">
      <div class="ai-author-badge">
        <div class="brand-icon-box" style="width:20px; height:20px; border-radius:5px;">
          <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
        </div>
        <span style="font-weight:600; font-size:13px; color:var(--ink-heading);">NetOps AI Agent</span>
        <span id="${turnId}-source" role="status" style="font-size:11px; color:var(--ink-subtle);">Đang xác định nguồn dữ liệu</span>
      </div>

      <div class="turn-tab-bar">
        <button type="button" class="turn-tab-pill ${currentTab === 'overview' ? 'active' : ''}" data-tab="overview" onclick="switchVisualTab('overview')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>
          Tổng quan (RCA)
        </button>
        <button type="button" class="turn-tab-pill ${currentTab === 'topology' ? 'active' : ''}" data-tab="topology" onclick="switchVisualTab('topology')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="2" x2="12" y2="22"></line><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1 4-10z"></path></svg>
          Sơ đồ định tuyến
        </button>
        <button type="button" class="turn-tab-pill ${currentTab === 'telemetry' ? 'active' : ''}" data-tab="telemetry" onclick="switchVisualTab('telemetry')">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
          Biểu đồ & Quét cổng
        </button>
      </div>
    </div>
  `;
}

function renderOverviewPanel(turnId) {
  return `
    <div id="${turnId}-security-banner" style="display:none; padding:12px 14px; border-radius:10px; border:1px solid #fca5a5; background:#fff5f5; color:#991b1b; font-size:13px; line-height:1.5;"></div>

    <div class="ai-chat-card">
      <div class="ai-chat-title">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="20 6 9 17 4 12"></polyline></svg>
        Phân tích nguyên nhân gốc rễ (RCA) & Hướng khắc phục
      </div>
      <div class="ai-chat-body" id="${turnId}-ai-text"></div>
      <span class="caret-blink" id="${turnId}-caret"></span>
      <div id="${turnId}-metrics-bar" style="margin-top:12px; padding-top:10px; border-top:1px solid var(--border); font-size:12px; color:var(--ink-muted); font-family:'JetBrains Mono', monospace; display:none;"></div>
    </div>

    <div id="${turnId}-tools-live" style="display:none; flex-direction:column; gap:8px;"></div>

    <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap:12px;">
      <div class="scenario-card" style="padding:14px 16px;">
        <div style="font-size:11px; color:var(--ink-muted); text-transform:uppercase;">Ping Reachability</div>
        <div style="font-size:14px; font-weight:700; color:#10b981;" id="${turnId}-sum-ping">Chưa có dữ liệu</div>
      </div>
      <div class="scenario-card" style="padding:14px 16px;">
        <div style="font-size:11px; color:var(--ink-muted); text-transform:uppercase;">DNS Resolution</div>
        <div style="font-size:14px; font-weight:700; color:#10b981;" id="${turnId}-sum-dns">Chưa có dữ liệu</div>
      </div>
      <div class="scenario-card" style="padding:14px 16px;">
        <div style="font-size:11px; color:var(--ink-muted); text-transform:uppercase;">TCP Port State</div>
        <div style="font-size:14px; font-weight:700; color:#ef4444;" id="${turnId}-sum-port">Chưa có dữ liệu</div>
      </div>
      <div class="scenario-card" style="padding:14px 16px;">
        <div style="font-size:11px; color:var(--ink-muted); text-transform:uppercase;">Lab Log (read_log)</div>
        <div style="font-size:14px; font-weight:700; color:#64748b;" id="${turnId}-sum-log">Chưa có dữ liệu</div>
      </div>
    </div>
  `;
}
