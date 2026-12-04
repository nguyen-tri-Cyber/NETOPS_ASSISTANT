import { state as s, request, canOperate } from "./state.js";
import {
  escapeHTML as e,
  empty,
  panel,
  table,
  badge,
  formatTime as time,
  number,
} from "./core.mjs";
import { historyView, deviceOptions, setupView } from "./network-views.js";
import { latencyChart } from "./chart.js";
import { scopedDevices, classification, icmpSampleText } from "./targets.mjs";
import { loadHistory } from "./data.js";

let version = 0;
export async function loadMonitoringWorkspace(render) {
  if (s.monitoringTab === "history") return loadHistory(render);
  const current = ++version,
    csrf = s.csrf, category = s.targetCategory;
  s.observabilityError = "";
  try {
    if (s.monitoringTab === "tools") {
      const rows = s.selected
        ? await request(`/devices/${s.selected}/diagnostics`)
        : [];
      if (current === version && csrf === s.csrf && category === s.targetCategory) s.diagnostics = rows;
    }
    if (s.monitoringTab === "topology") {
      const data = await request("/topology" + (category ? "?target_category=" + category : ""));
      if (current === version && csrf === s.csrf && category === s.targetCategory) s.topology = data;
    }
    if (s.monitoringTab === "telemetry") {
      const data = await request(
        "/telemetry?" + new URLSearchParams({...(s.selected ? {device_id:s.selected} : {}), ...(category ? {target_category:category} : {})}),
      );
      if (current === version && csrf === s.csrf && category === s.targetCategory) s.telemetry = data;
    }
  } catch (error) {
    if (current === version && csrf === s.csrf && category === s.targetCategory)
      s.observabilityError = error.message;
  }
  if (current === version && csrf === s.csrf && category === s.targetCategory) render();
}

export function monitoringWorkspace() {
  const tabs = [
    ["history", "Lịch sử giám sát"],
    ["tools", "Công cụ chẩn đoán"],
    ["topology", "Network Topology"],
    ["telemetry", "Telemetry"],
  ];
  const navigation = `<nav class="workspace-tabs" aria-label="Chế độ giám sát">${tabs.map(([id, label]) => `<button type="button" data-action="monitoring-tab" data-id="${id}" ${s.monitoringTab === id ? 'aria-current="page"' : ""}>${label}</button>`).join("")}</nav>`;
  if (s.observabilityError)
    return (
      navigation +
      `<div class="notice error">${e(s.observabilityError)}</div><button class="button" data-action="retry-workspace">Thử lại</button>`
    );
  if (s.monitoringTab === "history") return navigation + historyView();
  if (s.monitoringTab === "topology") return navigation + topologyView();
  if (s.monitoringTab === "telemetry") return navigation + telemetryView();
  return navigation + diagnosticsView();
}

function selector() {
  return `<div class="filters"><label>Thiết bị<select id="history-device">${deviceOptions(s.selected)}</select></label></div>`;
}
function diagnosticDraft() {
  const device = s.devices.find((d) => String(d.id) === s.selected);
  const initial = device?.service_type === "icmp" ? "ping" : device?.service_type || "ping";
  const draft = s.diagnosticDrafts[s.selected] ||= { protocol: initial, tools: {} };
  const fields = draft.tools[draft.protocol] ||= { port: "", path: "" };
  return { draft, fields };
}

// Store each tool independently so switching tools never overwrites another draft.
export function updateDiagnosticDraft({ name, value }) {
  if (!s.selected || !["protocol", "port", "path"].includes(name)) return;
  const { draft, fields } = diagnosticDraft();
  if (name === "protocol") {
    if (["ping", "dns", "tcp", "http", "https", "tls"].includes(value)) draft.protocol = value;
  } else fields[name] = value;
}

function diagnosticsView() {
  if (!s.devices.length) return setupView();
  const device = s.devices.find((d) => String(d.id) === s.selected);
  const { draft, fields } = diagnosticDraft();
  const rows = s.diagnostics
    .map(
      (d) =>
        `<tr><td class="num">#${d.id}</td><td class="num">${e(time(d.measured_at))}</td><td class="mono">${e(d.protocol.toUpperCase())}</td><td>${badge(d.result.ok ? "online" : "offline")}</td><td class="num">${d.result.latency_ms == null ? "—" : number(d.result.latency_ms)}${d.protocol === "icmp" ? `<div class="form-help">${e(icmpSampleText(d.result))}</div>` : ""}</td><td class="num">${e(d.result.http_status ?? "—")}</td><td class="mono">${e(d.result.cert_expires_at ? time(d.result.cert_expires_at) : d.result.error_code || "—")}</td><td class="mono">${e(d.source)}</td></tr>`,
    )
    .join("");
  const form = canOperate()
    ? `<form id="diagnostic-form" class="panel-body"><div class="form-grid"><label>Công cụ<select id="diagnostic-protocol" name="protocol">${[
        ["ping", "Ping · ICMP"],
        ["dns", "DNS"],
        ["tcp", "TCP"],
        ["http", "HTTP"],
        ["https", "HTTPS"],
        ["tls", "TLS · Chứng chỉ"],
      ]
        .map(([v, t]) => `<option value="${v}"${v === draft.protocol ? " selected" : ""}>${t}</option>`)
        .join(
          "",
        )}</select></label><label>Cổng tùy chọn<input id="diagnostic-port" name="port" value="${e(fields.port)}" type="number" min="1" max="65535" placeholder="TCP/TLS cần cổng"></label><label class="full">Đường dẫn / Tên cần phân giải<input id="diagnostic-path" name="path" value="${e(fields.path)}" placeholder="HTTP: /health · DNS server: /ten-mien"></label></div><p class="form-help" style="margin:12px 0">Tự giữ nội dung theo từng thiết bị và công cụ trong phiên làm việc. Chỉ chạy trên thiết bị đã chọn và được cấp phép. Kết quả lưu riêng; không thay đổi cấu hình hoặc trạng thái sự cố định kỳ.</p><button class="button primary" type="submit" ${!device || !device.authorized || !device.enabled || s.diagnosticBusy ? "disabled" : ""}>${s.diagnosticBusy ? "Đang kiểm tra…" : "Chạy chẩn đoán"}</button></form>`
    : '<div class="panel-body notice info">Viewer chỉ đọc kết quả; Operator hoặc Admin có quyền chạy công cụ.</div>';
  return (
    selector() +
    panel(
      "Chẩn đoán trực tiếp",
      device
        ? e(device.name) + " · đích lấy từ cấu hình thiết bị"
        : "Chọn thiết bị trước khi chạy phép kiểm tra.",
      (s.diagnosticError
        ? `<div class="notice error">${e(s.diagnosticError)}</div>`
        : "") +
        form +
        (rows
          ? table(
              [
                "ID",
                "Thời điểm",
                "Công cụ",
                "Kết quả",
                "Độ trễ (ms)",
                "HTTP",
                "Chứng chỉ / Lỗi",
                "Nguồn",
              ],
              rows,
            )
          : empty(
              "Chưa có kết quả chẩn đoán",
              "Chọn thiết bị và chạy một công cụ khi đủ quyền.",
            )),
    )
  );
}
export async function runDiagnostic(render) {
  if (!s.selected || !canOperate() || s.diagnosticBusy) return;
  const form = document.getElementById("diagnostic-form");
  if (!form?.reportValidity()) return;
  const values = new FormData(form),
    payload = { protocol: values.get("protocol") };
  if (values.get("port")) payload.port = Number(values.get("port"));
  if (values.get("path")) payload.path = values.get("path");
  for (const name of ["protocol", "port", "path"])
    updateDiagnosticDraft({ name, value: values.get(name) || "" });
  const id = s.selected,
    csrf = s.csrf;
  s.diagnosticBusy = true;
  s.diagnosticError = "";
  render();
  try {
    await request(`/devices/${id}/diagnostics`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (csrf === s.csrf && s.selected === id)
      await loadMonitoringWorkspace(render);
  } catch (error) {
    if (csrf === s.csrf) s.diagnosticError = error.message;
  } finally {
    if (csrf === s.csrf) {
      s.diagnosticBusy = false;
      render();
    }
  }
}

function topologyView() {
  if (!s.topology)
    return empty("Đang tải topology", "Đọc danh sách thiết bị từ database…");
  const data = s.topology;
  return (
    `<div class="notice info">${e(data.notice)}</div>` +
    panel(
      "Sơ đồ thiết bị và đích dịch vụ",
      "Nguồn: " + e(data.source) + " · Giới hạn 200 thiết bị.",
      data.nodes.length
        ? `<div class="panel-body topology-grid">${scopedDevices(data.nodes, s.targetCategory).map((d) => `<article class="topology-node"><h3>${e(d.name)}</h3><p class="target-kind">${e(classification(d))}</p><p class="mono">${e(d.host)} · ${e(d.service_type.toUpperCase())}</p><div>${badge(!d.authorized ? "unauthorized" : !d.enabled ? "disabled" : d.status)}</div><p>Phép đo: ${e(time(d.last_measured_at))}</p><p>Nguồn cấu hình: ${e(d.source)}</p><button class="button small" data-action="history" data-id="${d.id}">Xem lịch sử →</button></article>`).join("")}</div>`
        : empty(
            "Chưa có thiết bị",
            "Thêm thiết bị để hiển thị inventory topology.",
          ),
    )
  );
}
function telemetryView() {
  const data = s.telemetry;
  if (!data)
    return (
      selector() +
      empty("Đang tải telemetry", "Đọc các chỉ số đã lưu trong PostgreSQL…")
    );
  const rows = data.metrics
    .map(
      (m) =>
        `<tr><td>${e(s.devices.find((d) => d.id === m.device_id)?.name || "#" + m.device_id)}</td><td class="num">${e(time(m.measured_at))}</td><td class="mono">${e(m.name)}</td><td class="num">${number(m.value)} ${e(m.unit)}</td><td class="mono">${e(data.source)}</td></tr>`,
    )
    .join("");
  const chart = s.selected
    ? latencyChart(
        data.metrics
          .filter((m) => m.name === "latency" && m.unit === "ms")
          .map((m) => ({
            checked_at: m.measured_at,
            latency_ms: m.value,
            ok: null,
          })),
      )
    : "";
  return (
    selector() +
    `<div class="notice info">${e(data.notice)}</div>` +
    panel(
      "Telemetry có nguồn xác thực",
      "Nguồn: " + e(data.source) + " · Tối đa " + data.limit + " mẫu gần nhất.",
      (chart ? `<div class="chart-wrap">${chart}</div>` : "") +
        (rows
          ? table(["Thiết bị", "Thời điểm", "Chỉ số", "Giá trị", "Nguồn"], rows)
          : empty(
              "Chưa có telemetry",
              "Chờ phép đo đầu tiên; không hiển thị chỉ số giả.",
            )),
    )
  );
}
