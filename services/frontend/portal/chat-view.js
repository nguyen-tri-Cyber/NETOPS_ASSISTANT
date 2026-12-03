import { state as s, canOperate } from "./state.js";
import { escapeHTML as e, number, renderMarkdown, formatTime } from "./core.mjs";

const names = {
  ping_host: "Ping / ICMP",
  dns_lookup: "Phân giải DNS",
  check_port: "Kiểm tra TCP",
  read_log: "Đọc nhật ký đã cấp phép",
  monitoring_evidence: "Bằng chứng PostgreSQL",
  get_metrics: "Telemetry qua Monitoring MCP",
  evidence_references: "Tham chiếu bằng chứng đã kiểm tra",
  query_data: "Tra cứu dữ liệu hệ thống",
};
const fields = {
  reachable: "Có phản hồi",
  returncode: "Mã kết thúc",
  open: "Cổng mở",
  status: "Trạng thái",
  protocol: "Giao thức",
  latency_ms: "Độ trễ (ms)",
  count: "Số gói",
  address_count: "Số địa chỉ",
  line_count: "Số dòng",
  resolved_ip: "IP đã phân giải",
  error_code: "Mã lỗi",
  error_kind: "Loại lỗi",
  measured_at: "Thời điểm đo",
  dns_reason: "Chi tiết bộ phân giải DNS",
  observed_at: "Thời điểm đọc",
  total: "Tổng bản ghi khớp",
  next_before_id: "Con trỏ trang tiếp",
};
export function toolCards(tools = s.aiTools) {
  return tools
    .map((t) => {
      const entries = Object.entries(t.data || {}).filter(
        ([k, v]) =>
          fields[k] && ["string", "number", "boolean"].includes(typeof v),
      );
      const summary =
        t.name === "monitoring_evidence"
          ? `${t.data?.monitored_total ?? t.data?.devices?.length ?? 0} thiết bị đang giám sát · ${t.data?.inventory_total ?? t.data?.devices?.length ?? 0} đã khai báo · ${t.data?.open_incidents ?? "—"} sự cố đang mở${t.data?.scope === "device" ? " · Chi tiết thiết bị đã chọn" : ""}`
          : t.name === "get_metrics"
            ? `${t.data?.metrics?.length ?? 0} mẫu đã đo`
            : t.name === "evidence_references"
              ? `${Object.keys(t.data?.observations || {}).length} nhận xét từ dữ liệu thực tế`
              : t.name === "query_data" && t.ok
                ? `${t.data?.resource || ""} · ${t.data?.records?.length ?? 0}/${t.data?.total ?? 0} bản ghi · ${t.data?.next_before_id ? "Còn trang tiếp" : t.data?.groups_truncated ? "Danh sách nhóm đã rút gọn" : "Đã đọc"}`
                : t.error || "";
      const status = t.running
        ? '<span class="status-badge">Đang thực thi</span>'
        : t.incomplete
          ? '<span class="status-badge unknown">Chưa nhận đủ kết quả</span>'
          : `<span class="status-badge ${t.ok ? "online" : "offline"}">${t.ok ? "Đã thực thi" : ({ measurement: "Phép đo không đạt", policy: "Bị chặn phạm vi", execution: "Không thực thi được", validation: "Tham số không hợp lệ" }[t.data?.error_kind] || "Thực thi thất bại")}</span>`;
      const references = t.name === "query_data" && t.ok
        ? `<details><summary>Bộ lọc và dữ liệu đã đọc (JSON)</summary><pre>${e(JSON.stringify(t.data, null, 2))}</pre></details>`
        : t.name === "evidence_references"
        ? Object.entries(t.data?.observations || {}).map(([ref, text]) => `<p><span class="mono">[${e(ref)}]</span> ${e(text)}</p>`).join("") : "";
      return `<article class="tool-card"><strong>${e(names[t.name] || t.name)}</strong> ${status}<p>Nguồn: ${e(t.source || "agent")} · ${e(summary)}</p>${entries.length ? `<dl>${entries.map(([k, v]) => `<dt>${e(fields[k])}</dt><dd>${e(["measured_at", "observed_at"].includes(k) ? formatTime(v) : typeof v === "boolean" ? (v ? "Có" : "Không") : v)}</dd>`).join("")}</dl>` : ""}${references}</article>`;
    })
    .join("");
}
export function usageView(u = s.aiUsage) {
  if (!u) return "";
  const provider = u.provider === "zoho" ? "Zoho QuickML" : u.provider;
  const source = provider ? `<span>${e(provider)}${u.model ? ` · ${e(u.model)}` : ""}</span>` : "";
  return source + [
    ["input_tokens", "Token đầu vào"],
    ["output_tokens", "Token đầu ra"],
    ["cost_usd", "Chi phí (USD)"],
    ["ttft_ms", "TTFT Gateway (ms)"],
    ["latency_ms", "Thời gian Gateway (ms)"],
  ]
    .filter(([k]) => u[k] != null)
    .map(
      ([k, t]) =>
        `<span>${t}: <strong class="num">${k === "cost_usd" ? e(Number(u[k]).toLocaleString("vi-VN", { maximumFractionDigits: 8 })) : number(u[k])}</strong></span>`,
    )
    .join("");
}
function modelLabel() {
  const gateway = s.services?.gateway;
  if (!gateway) return "Đang kiểm tra mô hình…";
  if (!gateway.available) return "Chưa kết nối được dịch vụ AI";
  const provider = gateway.mode === "zoho" ? "Zoho QuickML" : gateway.mode === "gemini" ? "Gemini" : "AI Gateway";
  return `${provider}${gateway.model || gateway.deployment ? " · " + (gateway.model || gateway.deployment) : ""}`;
}

export function conversationView() {
  if (!s.aiMessages.length) return `<div class="chat-empty"><span class="chat-avatar" aria-hidden="true">N</span><h3>Bạn cần kiểm tra điều gì?</h3><p>Hỏi về thiết bị, sự cố hoặc tình trạng hệ thống.<br>Các câu trả lời sẽ được giữ trong cuộc trò chuyện này.</p></div>`;
  return s.aiMessages.map(message => {
    if (message.role === "user") return `<article class="chat-message chat-message-user" aria-label="Tin nhắn của bạn"><div class="chat-user-bubble">${e(message.content)}</div></article>`;
    const waiting = ["pending", "streaming"].includes(message.status);
    const content = message.content ? renderMarkdown(message.content) : waiting ? '<span class="chat-thinking" role="status">Đang trả lời<span aria-hidden="true">…</span></span>' : "";
    const tools = message.tools || [];
    return `<article class="chat-message chat-message-assistant" aria-label="Phản hồi của trợ lý"><span class="chat-avatar" aria-hidden="true">N</span><div class="chat-reply"><div class="chat-message-heading">${["monitoring.inventory", "monitoring.data"].includes(message.source) ? "Dữ liệu giám sát · PostgreSQL" : "NetOps Assistant"}</div><div class="chat-message-content">${content}</div>${message.notice ? `<p class="chat-message-notice ${message.status === "error" ? "chat-error" : ""}" role="status">${e(message.notice)}</p>` : ""}${tools.length ? `<details class="chat-evidence"><summary>Bằng chứng và công cụ · ${tools.length}</summary><div class="chat-tools">${toolCards(tools)}</div></details>` : ""}${message.usage ? `<div class="chat-message-usage">${usageView(message.usage)}</div>` : ""}</div></article>`;
  }).join("");
}

export function syncConversation(forceScroll = false) {
  const log = document.getElementById("chat-transcript");
  if (!log) return;
  const nearBottom = forceScroll || log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  log.innerHTML = conversationView();
  if (nearBottom) log.scrollTop = log.scrollHeight;
  const label = document.getElementById("chat-model-label");
  if (label) label.textContent = modelLabel();
}

export function chatView() {
  const services = s.services
    ? Object.entries(s.services)
        .map(
          ([name, d]) =>
            `<span class="status-badge ${d.available ? "online" : "offline"}">${e({ agent: "AI Agent", gateway: "AI Gateway", mcp_tools: "MCP Tools" }[name] || name)} · ${e(d.available ? d.mode : "Không kết nối")}</span>`,
        )
        .join(" ")
    : '<span class="muted">Đang kiểm tra dịch vụ AI…</span>';
  return `<section class="panel chat-panel" aria-label="Hội thoại với trợ lý"><header class="chat-heading"><div><h2>Trợ lý NetOps</h2><p id="chat-model-label">${e(modelLabel())}</p></div><button class="button small" type="button" data-action="new-chat" aria-label="Bắt đầu cuộc trò chuyện mới">＋ Cuộc trò chuyện mới</button></header><div id="chat-transcript" class="chat-transcript" role="log" aria-label="Lịch sử hội thoại" aria-live="polite" aria-relevant="additions text" tabindex="0">${conversationView()}</div>${canOperate() ? `<form id="chat-form" class="chat-composer"><label class="sr-only" for="chat-question">Tin nhắn cho trợ lý</label><div class="chat-input-box"><textarea id="chat-question" name="question" rows="2" required maxlength="1200" placeholder="Nhắn cho trợ lý NetOps…" aria-describedby="chat-input-help">${e(s.aiQuestion)}</textarea><div class="chat-input-actions"><span class="chat-input-hint">${s.aiBusy ? "Bạn có thể soạn câu tiếp theo" : "Enter để gửi · Shift + Enter xuống dòng"}</span>${s.aiBusy ? '<button class="button" type="button" data-action="cancel-ai" aria-label="Dừng câu trả lời">■ Dừng</button>' : '<button class="button primary chat-send" type="submit" aria-label="Gửi tin nhắn">↑ Gửi</button>'}</div></div><p id="chat-input-help" class="form-help">Chọn thiết bị để chẩn đoán trực tiếp. Có thể hỏi tên, địa chỉ, cấu hình, lịch sử đo, sự cố và thông báo toàn hệ thống; mỗi trang tối đa 50 bản ghi. AI có thể sai; hãy đối chiếu bằng chứng.</p></form>` : '<div class="panel-body notice info">Operator và Admin có quyền gửi tin nhắn. Viewer chỉ đọc bằng chứng.</div>'}<details class="chat-service-details"><summary>Kết nối dịch vụ</summary><div class="chat-services">${services}</div></details></section>`;
}
