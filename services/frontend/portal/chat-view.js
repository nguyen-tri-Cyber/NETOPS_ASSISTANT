import { state as s, canOperate } from "./state.js";
import { escapeHTML as e, panel, number, renderMarkdown } from "./core.mjs";

const names = {
  ping_host: "Ping / ICMP",
  dns_lookup: "Phân giải DNS",
  check_port: "Kiểm tra TCP",
  read_log: "Đọc nhật ký đã cấp phép",
  monitoring_evidence: "Bằng chứng PostgreSQL",
  get_metrics: "Telemetry qua Monitoring MCP",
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
};
export function toolCards() {
  return s.aiTools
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
            : t.error || "";
      const status = t.running
        ? '<span class="status-badge">Đang thực thi</span>'
        : t.incomplete
          ? '<span class="status-badge unknown">Chưa nhận đủ kết quả</span>'
          : `<span class="status-badge ${t.ok ? "online" : "offline"}">${t.ok ? "Đã thực thi" : "Thực thi thất bại"}</span>`;
      return `<article class="tool-card"><strong>${e(names[t.name] || t.name)}</strong> ${status}<p>Nguồn: ${e(t.source || "agent")} · ${e(summary)}</p>${entries.length ? `<dl>${entries.map(([k, v]) => `<dt>${e(fields[k])}</dt><dd>${e(typeof v === "boolean" ? (v ? "Có" : "Không") : v)}</dd>`).join("")}</dl>` : ""}</article>`;
    })
    .join("");
}
export function usageView() {
  const u = s.aiUsage;
  if (!u) return "";
  return [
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
export function chatView() {
  const services = s.services
    ? Object.entries(s.services)
        .map(
          ([name, d]) =>
            `<span class="status-badge ${d.available ? "online" : "offline"}">${e({ agent: "AI Agent", gateway: "AI Gateway", mcp_tools: "MCP Tools" }[name] || name)} · ${e(d.available ? d.mode : "Không kết nối")}</span>`,
        )
        .join(" ")
    : '<span class="muted">Đang kiểm tra dịch vụ AI…</span>';
  return panel(
    "Trợ lý AI thống nhất",
    "Agent → AI Gateway → MCP Tools · Câu hỏi thống kê đọc trực tiếp PostgreSQL.",
    `<div class="chat-services">${services}</div>${canOperate() ? `<form id="chat-form" class="chat-composer"><label for="chat-question">Câu hỏi hoặc yêu cầu chẩn đoán<textarea id="chat-question" name="question" required maxlength="1200" placeholder="Phân tích các sự cố đang mở hoặc kiểm tra thiết bị đã chọn…" ${s.aiBusy ? "disabled" : ""}>${e(s.aiQuestion)}</textarea></label><div class="row-actions"><button class="button primary" type="submit" ${s.aiBusy ? "disabled" : ""}>${s.aiBusy ? "Đang phân tích…" : "Gửi cho Trợ lý AI"}</button>${s.aiBusy ? '<button class="button" type="button" data-action="cancel-ai">Dừng</button>' : ""}</div><p class="form-help">Chọn thiết bị để cho phép Agent chạy công cụ trên đúng đích được cấp phép. Không chọn thiết bị: phân tích tổng quan từ dữ liệu đã lưu.</p></form>` : '<div class="panel-body notice info">Viewer chỉ đọc bằng chứng. Operator và Admin có quyền sử dụng AI Agent.</div>'}<div id="ai-tools" class="chat-tools">${toolCards()}</div><div id="ai-status" class="notice info" role="status" style="margin:12px 14px" ${s.aiStatus ? "" : "hidden"}>${e(s.aiStatus)}</div><div id="ai-answer" class="ai-answer" ${s.answer ? "" : "hidden"}>${renderMarkdown(s.answer)}</div><div id="ai-usage" class="usage-row" ${s.aiUsage ? "" : "hidden"}>${usageView()}</div>`,
  );
}
