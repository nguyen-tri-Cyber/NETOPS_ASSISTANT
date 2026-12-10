import {
  state as s,
  request,
  requestList,
  canAdmin,
  canOperate,
} from "./state.js";
import {
  escapeHTML as e,
  formatTime,
  csvCell,
  empty,
  labels,
  incidentOpen,
  incidentState,
  deviceState,
  badge,
  panel,
  icon,
} from "./core.mjs";
import { overviewView, devicesView, reportsView } from "./network-views.js";
import { overviewLatencySelection } from './overview-latency.mjs';
import { incidentsView, notificationsView, aiView } from "./incident-views.js";
import { settingsView } from "./settings-views.js";
import { loadProposals, approvalDialog } from './approvals.js';
import { categories, categorySelect, scopedDevices, classification, measurementHelp } from './targets.mjs';
import { deviceDialog, confirmDialog } from "./dialogs.js";
import {
  loadMonitoringWorkspace,
  monitoringWorkspace,
  runDiagnostic,
  updateDiagnosticDraft,
} from "./monitoring-workspace.js";
import { createUserDialog } from "./user-management.js";
import { snmpView, snmpAction, invalidateSnmp } from './snmp.js';
import { discoveryView, inventoryView, discoveryAction, loadDiscovery, invalidateDiscovery } from './discovery.js';
import { labView, labAction, loadLab, invalidateLab } from './lab.js';
import {
  loadOverviewChecks,
  changeOverviewCategory,
  loadHistory,
  loadEvidence,
  diagnose,
  stopAI,
  invalidateRequests,
  clearConversation,
  reconcileEvidenceContext,
  resetEvidenceContext,
} from "./data.js";

const $ = (id) => document.getElementById(id);
const pages = {
  labs: ['Giám sát phòng máy', 'Theo dõi phòng máy từ bằng chứng thực tế và phép đo đã được cấp quyền.', labView],
  discovery: ['Khám phá mạng', 'Phát hiện thiết bị trong phạm vi mạng được quản trị viên cho phép.', discoveryView],
  inventory: ['Kiểm kê thiết bị', 'Lưu bằng chứng nhận diện, lịch sử IP và xác nhận quyền giám sát.', inventoryView],
  snmp: ['SNMP Monitoring', 'Dữ liệu cổng mạng và băng thông được thiết bị cung cấp.', snmpView],
  overview: [
    "Tổng quan",
    "Nắm bắt sức khỏe mạng và những việc cần ưu tiên.",
    overviewView,
  ],
  devices: [
    "Tất cả mục tiêu",
    "Quản lý thiết bị và phạm vi giám sát được cấp phép.",
    devicesView,
  ],
  infrastructure: ['Hạ tầng mạng', 'Quản lý Router, Switch, Firewall, máy chủ và máy ảo.', devicesView],
  services: ['Dịch vụ & Website', 'Quản lý Website, API, Database, DNS, SSH và TLS.', devicesView],
  monitoring: [
    "Giám sát mạng",
    "Theo dõi phép đo, chẩn đoán, topology và telemetry.",
    monitoringWorkspace,
  ],
  incidents: [
    "Sự cố",
    "Tiếp nhận, đối chiếu bằng chứng và phân tích sự cố.",
    incidentsView,
  ],
  ai: [
    "Trợ lý AI",
    "Phân tích dựa trên bằng chứng đã đo và lưu trữ.",
    aiView,
  ],
  notifications: [
    "Thông báo",
    "Theo dõi trạng thái gửi và lịch sử thông báo Telegram.",
    notificationsView,
  ],
  reports: [
    "Báo cáo",
    "Tổng hợp dữ liệu vận hành và xuất báo cáo theo phạm vi đã tải.",
    reportsView,
  ],
  settings: [
    "Cài đặt",
    "Quản lý phiên kết nối, tùy chọn hiển thị và quyền truy cập.",
    settingsView,
  ],
};
const navigationGroups = [
  ["monitor", "Giám sát", ["overview", "infrastructure", "services", "monitoring"]],
  ["inventory", "Thiết bị & phòng máy", ["discovery", "inventory", "labs"]],
  ["response", "Xử lý sự cố", ["incidents", "notifications", "ai"]],
  ["admin", "Quản trị", ["reports", "settings"]],
];
const targetPages = ["overview", "devices", "infrastructure", "services"];
let pollTimer,
  toastTimer,
  sessionVersion = 0,
  overviewFreshnessVersion = 0,
  refreshQueued = false;
let theme = "system";
try {
  theme = localStorage.getItem("netops-theme") || "system";
} catch {}
if (!["light", "dark", "system"].includes(theme)) theme = "system";
const media = matchMedia("(prefers-color-scheme: dark)");
function applyTheme(value) {
  theme = value;
  const actual =
    value === "system" ? (media.matches ? "dark" : "light") : value;
  document.documentElement.dataset.theme = actual;
  $("theme-toggle").setAttribute(
    "aria-label",
    actual === "dark" ? "Chuyển giao diện sáng" : "Chuyển giao diện tối",
  );
  try {
    localStorage.setItem("netops-theme", theme);
  } catch {}
}
media.addEventListener("change", () => {
  if (theme === "system") applyTheme(theme);
});
applyTheme(theme);

function message(text = "", error = true) {
  $("global-message").hidden = !text;
  $("global-message").className = "notice" + (error ? " error" : " info");
  $("global-message").textContent = text;
}
function toast(text) {
  clearTimeout(toastTimer);
  $("toast").textContent = text;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => ($("toast").hidden = true), 5000);
}
function connection(text, kind = "") {
  $("connection").textContent = text;
  $("connection").className = "connection " + kind;
}

function renderDrawer() {
  const mask = $("drawer-mask"),
    drawer = $("drawer");
  if (!s.connected || !s.drawer) {
    mask.hidden = true;
    drawer.innerHTML = "";
    return;
  }
  const d = s.devices.find((x) => x.id === Number(s.drawer.deviceId));
  if (!d) {
    s.drawer = null;
    mask.hidden = true;
    drawer.innerHTML = "";
    return;
  }
  const inc = s.drawer.incidentId
    ? s.incidents.find((x) => x.id === Number(s.drawer.incidentId))
    : s.incidents.find((x) => x.device_id === d.id && incidentOpen(x));
  const note = inc
    ? s.notifications.find((n) => n.incident_id === inc.id)
    : null;
  const incBadge = inc ? badge(incidentState(inc)) : "";
  const incidentEnd = inc?.superseded_at || inc?.recovered_at;

  drawer.innerHTML = `<div class="drawer-head"><span class="section-label">${inc ? "CHI TIẾT SỰ CỐ #" + inc.id : "CHI TIẾT THIẾT BỊ #" + d.id}</span><button type="button" class="icon-button" data-action="close-drawer" aria-label="Đóng chi tiết">${icon("close")}</button></div><div><h2 style="font-size:20px;margin-bottom:4px">${e(d.name)}</h2><p class="target-kind">${e(classification(d))}</p><p class="mono muted">${e(d.host)} · ${e(d.service_type.toUpperCase())}${d.port ? " :" + d.port : ""}</p></div><div class="row-actions">${badge(deviceState(d))}${incBadge}</div><p class="measurement-help">${e(measurementHelp(d))}</p>${panel("Thông số giám sát", "Cấu hình và lịch đo trong PostgreSQL", `<div class="panel-body"><div class="info-grid" style="grid-template-columns:1fr 1fr"><div class="info-cell"><small>Chu kỳ đo</small><strong class="num">${d.interval_seconds} giây</strong></div><div class="info-cell"><small>Thời gian chờ</small><strong class="num">${d.timeout_seconds} giây</strong></div></div><p class="muted" style="margin-top:10px;font-size:11px">Lần đo tiếp theo: ${e(formatTime(d.next_check_at))}</p></div>`)}${inc ? panel("Tiến trình sự cố #" + inc.id, "Xác nhận chỉ ghi nhận tiếp nhận; không tự đóng sự cố.", `<div class="panel-body timeline"><div class="timeline-row"><span class="dot red"></span><div><b>${e(inc.summary)}</b><small>${e(formatTime(inc.opened_at))} · ${inc.failure_count} phép đo thất bại</small></div></div><div class="timeline-row"><span class="dot ${note?.status === "sent" ? "green" : "muted"}"></span><div><b>Telegram: ${note ? e(labels[note.status] || note.status) : "Chưa có bản ghi"}</b><small>${note?.sent_at ? e(formatTime(note.sent_at)) : "Phụ thuộc cấu hình TELEGRAM_BOT_TOKEN & TELEGRAM_CHAT_ID"}</small></div></div><div class="timeline-row"><span class="dot ${inc.recovered_at ? "green" : "amber"}"></span><div><b>${incidentEnd ? e(labels[incidentState(inc)]) : inc.acknowledged_at ? "Đã tiếp nhận bởi " + e(inc.acknowledged_by) : "Chờ kỹ thuật viên tiếp nhận"}</b><small>${incidentEnd ? e(formatTime(incidentEnd)) : inc.acknowledged_at ? e(formatTime(inc.acknowledged_at)) : "Chưa xác nhận"}</small></div></div></div>`) : ""}<div style="display:grid;gap:8px">${inc && incidentOpen(inc) && !inc.acknowledged_at && canOperate() ? `<button type="button" class="button" data-action="acknowledge" data-id="${inc.id}">Xác nhận tiếp nhận sự cố</button>` : ""}<button type="button" class="button primary" data-action="${inc ? "incident" : "evidence"}" data-id="${inc ? inc.id : d.id}">Phân tích bằng AI</button><button type="button" class="button" data-action="history" data-id="${d.id}">Xem lịch sử giám sát</button>${canOperate() ? `<button type="button" class="button" data-action="check" data-id="${d.id}" ${!d.enabled || !d.authorized ? "disabled" : ""}>Chạy kiểm tra ngay</button>` : ""}</div>`;
  mask.hidden = false;
}

function render() {
  const oldTranscript = $("chat-transcript");
  const chatScroll = oldTranscript ? {top: oldTranscript.scrollTop,
    bottom: oldTranscript.scrollHeight - oldTranscript.scrollTop - oldTranscript.clientHeight < 80} : null;
  const active = document.activeElement;
  const activeId = $("view").contains(active) ? active.id : null;
  const selection = activeId && typeof active.selectionStart === "number"
    ? [active.selectionStart, active.selectionEnd] : null;
  $("login-screen").hidden = s.connected;
  $("app-shell").hidden = !s.connected;
  const page = pages[s.page];
  $("page-title").textContent = page[0];
  $("breadcrumb").textContent = page[0];
  $("page-description").textContent = page[1];

  const openIncidents = s.loaded
    ? s.incidents.filter(incidentOpen).length
    : 0;
  $("navigation").innerHTML = navigationGroups
    .map(([group, label, keys]) => {
      const labelId = `nav-${group}-label`;
      const links = keys.map((key) => {
        const badgeCount = key === "incidents" && openIncidents
          ? `<span class="nav-count">${openIncidents}</span>`
          : "";
        const iconName = key === "services" ? "web" : key;
        return `<a class="nav-item" href="#${key}" ${key === s.page ? 'aria-current="page"' : ""}>${icon(iconName, "ic nav-icon")}${e(pages[key][0])}${badgeCount}</a>`;
      }).join("");
      return `<div class="nav-group" role="group" aria-labelledby="${labelId}"><p class="nav-label" id="${labelId}">${e(label)}</p>${links}</div>`;
    })
    .join("");

  $("refresh").disabled = !s.connected || s.busy;
  $("refresh").textContent = s.busy ? "Đang đồng bộ…" : "↻ Làm mới";
  $("add-device").hidden = !canAdmin() || !targetPages.includes(s.page);
  $("add-device").textContent = "+ Thêm mục tiêu";
  $("role-chip").hidden = !s.role;
  const initial = (s.username || s.role || "U").slice(0, 1).toUpperCase();
  $("role-chip").innerHTML = s.role
    ? `<span class="avatar-badge" aria-hidden="true">${e(initial)}</span><span class="avatar-text">${e(s.username || s.role)} · ${e(s.role.toUpperCase())}</span>`
    : "";
  $("sidebar-env").textContent =
    s.mode === "lab" ? "Môi trường Lab" : "Vận hành thực tế";
  $("connect-button").textContent = "Đăng xuất";
  $("updated-at").textContent = s.updated
    ? "Đồng bộ " + formatTime(s.updated)
    : "Chưa đồng bộ";
  $("view").setAttribute("aria-busy", String(s.busy && !s.loaded));

  if (!s.connected) $("view").innerHTML = "";
  else if (s.page === "settings") $("view").innerHTML = page[2]();
  else if (!s.loaded)
    $("view").innerHTML = s.busy
      ? '<div class="loading-grid" aria-label="Đang tải dữ liệu">' +
        Array.from(
          { length: 4 },
          () =>
            '<div class="panel panel-body"><div class="skeleton"></div><div class="skeleton big"></div></div>',
        ).join("") +
        "</div>"
      : empty(
          "Chưa tải được dữ liệu",
          "Kiểm tra kết nối backend rồi thử đồng bộ lại.",
          '<button class="button" data-action="refresh">Thử lại</button>',
        );
  else $("view").innerHTML = (!['infrastructure', 'services', 'settings', 'labs'].includes(s.page)
    ? `<div class="workspace-scope">${categorySelect(s.targetCategory)}<p>Phạm vi: <strong>${e(categories[s.targetCategory] || 'Toàn hệ thống')}</strong></p></div>` : '') + page[2]();

  renderDrawer();
  const themeSelect = $("theme-select");
  if (themeSelect) themeSelect.value = theme;
  if (activeId) $(activeId)?.focus({ preventScroll: true });
  if (selection) $(activeId)?.setSelectionRange?.(...selection);
  const transcript = $("chat-transcript");
  if (transcript) transcript.scrollTop = !chatScroll || chatScroll.bottom ? transcript.scrollHeight : chatScroll.top;
  const composer = $("chat-question");
  if (composer) composer.style.height = Math.min(composer.scrollHeight, 160) + "px";
  syncMenu();
}

function syncMenu() {
  $("sidebar").inert =
    matchMedia("(max-width:767px)").matches &&
    !document.body.classList.contains("menu-open");
}

function schedulePoll() {
  clearTimeout(pollTimer);
  if (s.connected && s.refreshSeconds)
    pollTimer = setTimeout(async () => {
      if (
        document.visibilityState === "visible" &&
        !$("dialog").open &&
        !s.aiBusy
      )
        await refresh();
      else schedulePoll();
    }, s.refreshSeconds * 1000);
}

async function loadOverviewExtras(version) {
  if (!s.connected || version !== sessionVersion || s.page !== "overview")
    return;
  const { device: target } = overviewLatencySelection(s);
  const freshnessVersion = ++overviewFreshnessVersion;
  const category = s.targetCategory;
  const query = category ? "?target_category=" + encodeURIComponent(category) : "";
  const tasks = [
    request("/operations/freshness" + query)
      .catch(() => ({ unavailable: true }))
      .then((report) => {
        if (version !== sessionVersion || freshnessVersion !== overviewFreshnessVersion || category !== s.targetCategory) return;
        s.overviewFreshness = report;
        if (s.page === "overview") render();
      }),
    request("/services").then((services) => {
      if (version === sessionVersion) {
        s.services = services;
        if (s.page === "overview") render();
      }
    }),
  ];
  if (target) {
    tasks.push(loadOverviewChecks(target.id, render));
  } else {
    tasks.push(loadOverviewChecks("", render));
  }
  await Promise.allSettled(tasks);
}

async function refresh() {
  if (!s.connected) return;
  if (s.busy) {
    refreshQueued = true;
    return;
  }
  const version = sessionVersion;
  let extrasNeeded = false;
  refreshQueued = false;
  s.busy = true;
  render();
  try {
    const [devices, incidents, notifications] = await Promise.all([
      requestList("/devices"),
      requestList("/incidents?limit=500"),
      requestList("/notifications?limit=500"),
    ]);
    if (version !== sessionVersion) return;
    s.devices = devices;
    s.incidents = incidents;
    s.notifications = notifications;
    s.loaded = true;
    s.updated = new Date().toISOString();
    if (s.page === 'snmp' && s.snmpDevice && !s.snmpLoading) await snmpAction('snmp-refresh',s.snmpDevice,render);
    if (['discovery','inventory'].includes(s.page)) await loadDiscovery(render);
    if (s.page === 'labs') await loadLab(render);
    reconcileEvidenceContext();
    if (s.selected && !devices.some((d) => String(d.id) === s.selected)) {
      s.selected = "";
      s.checks = [];
      s.metrics = [];
    }
    if (
      s.overviewDevice &&
      !devices.some((d) => String(d.id) === s.overviewDevice)
    ) {
      s.overviewDevice = "";
      s.overviewChecks = [];
    }
    connection(s.mode === "lab" ? "Đã kết nối · Lab" : "Đã kết nối", "live");
    message();
    extrasNeeded = s.page === "overview";
    if (s.page === "monitoring") {
      if (s.monitoringTab === "history" && s.selected)
        await loadHistory(render);
      else if (s.monitoringTab !== "history")
        await loadMonitoringWorkspace(render);
    }
    if (s.page === "settings" && canAdmin()) await loadAudit();
    if (s.page === "ai" && s.evidenceDevice && !s.aiBusy)
      await loadEvidence(s.evidenceDevice, s.incidentContext, render, { refresh:true });
  } catch (error) {
    if (version !== sessionVersion) return;
    overviewFreshnessVersion++;
    s.overviewFreshness = { unavailable: true };
    connection(
      error.status === 401 ? "Cần xác thực lại" : "Backend gián đoạn",
      "error",
    );
    message(
      error.message +
        (s.loaded
          ? " Đang hiển thị dữ liệu cũ từ " + formatTime(s.updated) + "."
          : ""),
    );
    if (error.status === 401) {
      s.connected = false;
      s.role = null;
      s.token = "";
      invalidateRequests();
    }
  } finally {
    if (version === sessionVersion) {
      s.busy = false;
      render();
      if (refreshQueued) {
        refreshQueued = false;
        void refresh();
      } else {
        if (extrasNeeded) void loadOverviewExtras(version);
        schedulePoll();
      }
    }
  }
}
async function loadAudit() {
  if (!canAdmin()) return;
  const version = sessionVersion;
  await loadProposals();
  try {
    const rows = await requestList("/audit");
    const users = await requestList("/users");
    const telegram = await request("/settings/telegram");
    if (version === sessionVersion) {
      s.audit = rows;
      s.users = users;
      s.telegram = telegram;
      s.auditError = "";
    }
  } catch (error) {
    if (version === sessionVersion) s.auditError = error.message;
  }
}
function disconnect() {
  sessionVersion++;
  invalidateSnmp();
  invalidateDiscovery();
  invalidateLab();
  clearTimeout(pollTimer);
  invalidateRequests();
  Object.assign(s, {
    token: "",
    snmpDevice: null, snmpData: null, snmpPort: null, snmpError: '', snmpLoading: false,
    csrf: "",
    username: "",
    monitoringTab: "history",
    diagnostics: [],
    diagnosticBusy: false,
    diagnosticError: "",
    diagnosticDrafts: {},
    deviceService: "",
    deviceKind: "", targetCategory: "",
    topology: null,
    telemetry: null,
    observabilityError: "",
    services: null,
    users: [],
    aiQuestion: "",
    aiMessages: [],
    aiTools: [],
    aiUsage: null,
    aiContext: null,
    aiContextNotice: "",
    role: null,
    mode: null,
    connected: false,
    loaded: false,
    busy: false,
    updated: null,
    devices: [],
    incidents: [],
    notifications: [],
    audit: [],
    proposals: [],
    approvalNext: null,
    approvalError: '',
    auditError: "",
    checks: [],
    metrics: [],
    selected: "",
    overviewDevice: "",
    overviewChecks: [],
    overviewFreshness: null,
    overviewChecksLoading: false,
    drawer: null,
    evidence: null,
    evidenceDevice: null,
    evidenceLoading: false,
    evidenceError: "",
    incidentContext: null,
    answer: "",
    aiStatus: "",
    aiBusy: false,
  });
  connection("Chưa kết nối");
  message();
  render();
}
function acceptSession(info) {
  if (!["admin", "operator", "viewer"].includes(info.role))
    throw Error("Vai trò không được hỗ trợ.");
  s.role = info.role;
  s.username = info.username || info.role;
  s.csrf = info.csrf_token || "";
  s.mode = info.mode || "production";
  s.connected = true;
  connection("Đã đăng nhập", "live");
}
async function restoreSession() {
  try {
    acceptSession(await request("/session"));
    await refresh();
  } catch (error) {
    if (error.status !== 401) {
      $("login-error").hidden = false;
      $("login-error").textContent = error.message;
    }
    render();
  }
}
async function logout() {
  await request("/auth/logout", { method: "POST" });
  disconnect();
}
$("login-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target,
    button = form.querySelector("button");
  button.disabled = true;
  button.textContent = "Đang đăng nhập…";
  $("login-error").hidden = true;
  try {
    const info = await request("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: form.elements.username.value.trim(),
        password: form.elements.password.value,
      }),
    });
    form.elements.password.value = "";
    acceptSession(info);
    await refresh();
  } catch (error) {
    $("login-error").hidden = false;
    $("login-error").textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = "Đăng nhập";
  }
};

async function saved(text) {
  toast(text);
  await refresh();
}
async function navigate() {
  const key = location.hash.slice(1);
  if (['infrastructure', 'services'].includes(key) && s.targetCategory !== key) await changeCategory(key);
  if (key === 'overview' && s.targetCategory) await changeCategory('');
  s.page = Object.hasOwn(pages, key) ? key : "overview";
  s.drawer = null;
  document.body.classList.remove("menu-open");
  $("menu-toggle").setAttribute("aria-expanded", "false");
  if (s.page !== "ai" && s.aiBusy) stopAI();
  render();
  if (s.connected && s.loaded && ['discovery','inventory'].includes(s.page)) await loadDiscovery(render);
  if (s.connected && s.loaded && s.page === 'labs') await loadLab(render);
  if (s.connected && s.loaded && s.page === "overview") {
    void loadOverviewExtras(sessionVersion);
  }
  if (s.connected && s.loaded && s.page === "ai") {
    try {
      s.services = await request("/services");
      if (s.page === "ai") render();
    } catch (error) {
      message(error.message);
    }
  }
  if (s.connected && s.loaded && s.page === "settings" && canAdmin()) {
    await loadAudit();
    if (s.page === "settings") render();
  }
  if (
    s.connected &&
    s.loaded &&
    s.page === "monitoring" &&
    s.monitoringTab !== "history"
  )
    await loadMonitoringWorkspace(render);
  $("content").focus({ preventScroll: true });
}
function go(page) {
  if (s.page === page) render();
  else location.hash = page;
}

async function changeCategory(category) {
  if (category && !Object.hasOwn(categories, category)) return;
  s.targetCategory = category;
  s.overviewFreshness = null;
  overviewFreshnessVersion++;
  invalidateRequests();
  s.topology = null; s.telemetry = null;
  s.deviceKind = '';
  s.incidentDevice = '';
  const devices = scopedDevices(s.devices, category);
  if (!devices.some(d => String(d.id) === String(s.selected))) {
    s.selected = '';
    s.checks = []; s.metrics = []; s.diagnostics = [];
  }
  s.overviewDevice = ''; s.overviewChecks = [];
  resetEvidenceContext('', false, true);
}

async function action(name, id) {
  if (name.startsWith('lab-')) return labAction(name,id,render);
  if (name.startsWith('discovery-')) return discoveryAction(name,id,render);
  if (name === 'snmp' || name.startsWith('snmp-')) return snmpAction(name,id,render);
  if (name === 'refresh-approvals' || name === 'older-approvals') {
    await loadProposals(name === 'older-approvals'); render(); return;
  }
  if (name === 'agent-approve' || name === 'agent-reject') {
    const proposal=s.proposals.find(row=>row.id===String(id));
    if (proposal) approvalDialog(proposal,name==='agent-approve'?'approve':'reject',saved);
    return;
  }
  if (name === "new-chat") return clearConversation(render);
  if (name === "older-history" && s.selected) {
    const version = sessionVersion, selected = s.selected;
    const beforeCheck = s.checks.at(-1)?.id, beforeMetric = s.metrics.at(-1)?.id;
    const [checks, metrics] = await Promise.all([
      beforeCheck ? requestList(`/devices/${selected}/checks?limit=500&before_id=${beforeCheck}`) : [],
      beforeMetric ? requestList(`/devices/${selected}/metrics?limit=500&before_id=${beforeMetric}`) : [],
    ]);
    if (version !== sessionVersion || selected !== s.selected) return;
    const knownChecks = new Set(s.checks.map(row => row.id)), knownMetrics = new Set(s.metrics.map(row => row.id));
    s.checks = s.checks.concat(checks.filter(row => !knownChecks.has(row.id)));
    s.metrics = s.metrics.concat(metrics.filter(row => !knownMetrics.has(row.id)));
    if (!checks.length && !metrics.length) message("Đã tải hết lịch sử.");
    render();
    return;
  }
  if (name === "save-telegram" && canAdmin()) {
    const version = sessionVersion;
    const chat_ids = document.getElementById("telegram-recipients").value.split(/[\s,]+/).filter(Boolean);
    const telegram = await request("/settings/telegram", { method: "PUT", body: JSON.stringify({chat_ids, enabled: document.getElementById("telegram-enabled").checked}) });
    if (version !== sessionVersion) return;
    s.telegram = telegram;
    message("Đã lưu người nhận Telegram.");
    render();
    return;
  }
  if (name === "retry-notification" && canOperate()) {
    await request(`/notifications/${Number(id)}/retry`, { method: "POST" });
    message("Đã xếp lịch gửi lại tới người nhận chưa nhận được.");
    return refresh();
  }
  if (name === "older-notifications" || name === "older-incidents" || name === "older-audit") {
    const version = sessionVersion;
    const key = name.slice(6);
    if (key === "audit" && !canAdmin()) return;
    const rows = s[key];
    const before = rows.at(-1)?.id;
    if (!before) return;
    const more = await requestList(`/${key}?limit=100&before_id=${before}`);
    if (version !== sessionVersion) return;
    const known = new Set(rows.map(row => row.id));
    s[key] = rows.concat(more.filter(row => !known.has(row.id)));
    if (!more.length) message("Đã tải hết bản ghi.");
    render();
    return;
  }
  const d = s.devices.find((x) => x.id === Number(id));
  if (name === "connect") return logout();
  if (name === "disconnect") {
    await logout();
    return;
  }
  if (name === "refresh") return refresh();
  if (name === "kpi") {
    if (id === "incidents") {
      s.incidentStatus = "open";
      s.incidentDevice = "";
      go("incidents");
    } else {
      s.deviceStatus = id === "all" ? "" : id;
      s.deviceService = "";
      s.query = "";
      go(s.targetCategory || "devices");
    }
    return;
  }
  if (name === "overview-range") {
    s.overviewHours = Number(id);
    render();
    return;
  }
  if (name === "incident-tab") {
    s.incidentStatus = id;
    render();
    return;
  }
  if (name === "device-drawer" && d) {
    s.drawer = { type: "device", deviceId: d.id, incidentId: null };
    render();
    return;
  }
  if (name === "incident-drawer") {
    const inc = s.incidents.find((x) => x.id === Number(id));
    if (inc) {
      s.drawer = { type: "incident", deviceId: inc.device_id, incidentId: inc.id };
      render();
    }
    return;
  }
  if (name === "close-drawer") {
    s.drawer = null;
    render();
    return;
  }
  if (name === "create-user" && canAdmin())
    return createUserDialog(async () => {
      await loadAudit();
      render();
      toast("Đã cấp tài khoản.");
    });
  if (name === "monitoring-tab") {
    s.monitoringTab = id;
    await loadMonitoringWorkspace(render);
    render();
    return;
  }
  if (name === "run-diagnostic") return runDiagnostic(render);
  if (name === "retry-workspace") return loadMonitoringWorkspace(render);
  if (name === "add") return deviceDialog(null, saved);
  if (name === "edit" && d) return deviceDialog(d, saved);
  if (name === "delete" && d && canAdmin())
    return confirmDialog(
      "Xóa thiết bị?",
      `Xóa ${d.name} và toàn bộ lịch sử, sự cố, thông báo liên quan. Thao tác này không thể hoàn tác.`,
      "Xóa thiết bị",
      async () => {
        await request("/devices/" + d.id, { method: "DELETE" });
        s.drawer = null;
        await saved("Đã xóa thiết bị.");
      },
      true,
    );
  if (name === "history" && d) {
    s.drawer = null;
    s.selected = String(d.id);
    s.monitoringTab = "history";
    go("monitoring");
    return loadHistory(render);
  }
  if (name === "evidence" && d) {
    s.drawer = null;
    go("ai");
    return loadEvidence(d.id, null, render);
  }
  if (name === "incident") {
    const i = s.incidents.find((x) => x.id === Number(id));
    if (!i)
      throw Error(
        "Sự cố này không nằm trong 500 bản ghi gần nhất hoặc đã bị xóa.",
      );
    s.drawer = null;
    go("ai");
    return loadEvidence(i.device_id, i, render);
  }
  if (name === "check" && d && canOperate())
    return confirmDialog(
      "Chạy phép kiểm tra",
      `Gửi một phép kiểm tra thực tế tới ${d.name}. Kết quả được lưu vào lịch sử và có thể thay đổi trạng thái sự cố.`,
      "Chạy kiểm tra",
      async () => {
        const result = await request(`/devices/${d.id}/check`, { method: "POST" });
        await saved(result.ok ? "Kiểm tra thành công, đã lưu kết quả." :
          `Phép kiểm tra không đạt: ${result.detail || result.error_code || "Chưa xác định nguyên nhân"}. Xem lịch sử để biết chi tiết.`);
      },
    );
  if (name === "acknowledge" && canOperate())
    return confirmDialog(
      "Xác nhận tiếp nhận sự cố",
      `Ghi nhận bạn đã tiếp nhận sự cố #${id}. Hệ thống chỉ đánh dấu phục hồi sau các phép đo thành công.`,
      "Xác nhận tiếp nhận",
      async () => {
        await request(`/incidents/${id}/acknowledge`, { method: "POST" });
        await saved("Đã xác nhận tiếp nhận sự cố.");
      },
    );
  if (name === "retry-history") return loadHistory(render);
  if (name === "retry-evidence")
    return loadEvidence(s.evidenceDevice, s.incidentContext, render);
  if (name === "diagnose" && canOperate()) return diagnose(render);
  if (name === "cancel-ai") return stopAI();
  if (name === "clear-device-filter") {
    s.query = "";
    s.deviceStatus = "";
    s.deviceService = "";
    s.deviceKind = "";
    render();
    return;
  }
  if (name === "export") return exportReport();
}
function exportReport() {
  const rows = [
    ["Báo cáo NETOPS", formatTime(s.updated), "Tối đa 500 sự cố gần nhất"],
    [
      "Thiết bị",
      "Địa chỉ",
      "Phân hệ / Loại",
      "Phép đo",
      "Trạng thái",
      "Sự cố mở",
      "Sự cố đã phục hồi",
    ],
    ...scopedDevices(s.devices, s.targetCategory).map((d) => [
      d.name,
      d.host,
      classification(d),
      d.service_type,
      labels[deviceState(d)] || deviceState(d),
      s.incidents.filter((i) => i.device_id === d.id && incidentOpen(i)).length,
      s.incidents.filter((i) => i.device_id === d.id && i.recovered_at).length,
    ]),
  ];
  const url = URL.createObjectURL(
    new Blob(
      ["\uFEFF" + rows.map((row) => row.map(csvCell).join(",")).join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    ),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download =
    "netops-bao-cao-" + new Date().toISOString().slice(0, 10) + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

document.addEventListener("click", (event) => {
  if (event.target === $("drawer-mask") && s.drawer) {
    s.drawer = null;
    render();
    return;
  }
  const button = event.target.closest("[data-action]");
  if (button && !button.disabled) {
    button.disabled = true;
    Promise.resolve(action(button.dataset.action, button.dataset.id))
      .catch((error) => message(error.message))
      .finally(() => {
        button.disabled = false;
      });
  }
  if (
    document.body.classList.contains("menu-open") &&
    !event.target.closest("#sidebar,#menu-toggle")
  ) {
    document.body.classList.remove("menu-open");
    $("menu-toggle").setAttribute("aria-expanded", "false");
    syncMenu();
  }
});
document.addEventListener("input", (event) => {
  if (event.target.form?.id === "diagnostic-form" && event.target.name !== "protocol")
    updateDiagnosticDraft(event.target);
  if (event.target.id === "chat-question") {
    event.target.style.height = "auto";
    event.target.style.height = Math.min(event.target.scrollHeight, 160) + "px";
  }
  if (event.target.id === "chat-question") s.aiQuestion = event.target.value;
  if (event.target.id === "device-query") {
    const start = event.target.selectionStart;
    s.query = event.target.value;
    render();
    const input = $("device-query");
    input.focus();
    input.setSelectionRange(start, start);
  }
});
document.addEventListener("submit", (event) => {
  if (event.target.id === "diagnostic-form") {
    event.preventDefault();
    runDiagnostic(render);
  }
  if (event.target.id === "chat-form") {
    event.preventDefault();
    if (canOperate()) diagnose(render, s.aiQuestion);
  }
});
document.addEventListener("change", async (event) => {
  const value = event.target.value;
  if (event.target.id === 'target-category') {
    await changeCategory(value);
    render();
    if (s.page === 'overview') void loadOverviewExtras(sessionVersion);
    if (s.page === 'monitoring') await loadMonitoringWorkspace(render);
  }
  if (event.target.id === 'device-kind') { s.deviceKind = value; render(); }
  if (event.target.form?.id === "diagnostic-form") {
    updateDiagnosticDraft(event.target);
    if (event.target.name === "protocol") render();
  }
  if (event.target.id === "overview-device") {
    await loadOverviewChecks(value, render);
  }
  if (event.target.id === "overview-category") {
    await changeOverviewCategory(value, render);
  }
  if (event.target.id === "device-status") {
    s.deviceStatus = value;
    render();
  }
  if (event.target.id === "device-service") {
    s.deviceService = value;
    render();
  }
  if (event.target.id === "incident-status") {
    s.incidentStatus = value;
    render();
  }
  if (event.target.id === "incident-device") {
    s.incidentDevice = value;
    render();
  }
  if (event.target.id === "history-device") {
    s.selected = value;
    if (s.monitoringTab === "history") await loadHistory(render);
    else await loadMonitoringWorkspace(render);
  }
  if (event.target.id === "history-window") {
    s.hours = Number(value);
    render();
  }
  if (event.target.id === "ai-device") await loadEvidence(value, null, render);
  if (event.target.id === "theme-select") applyTheme(value);
  if (event.target.id === "refresh-interval") {
    s.refreshSeconds = Number(value);
    schedulePoll();
  }
});
$("connect-button").onclick = () =>
  logout().catch((error) => message(error.message));
$("add-device").onclick = () => deviceDialog(null, saved);
$("refresh").onclick = refresh;
$("theme-toggle").onclick = () =>
  applyTheme(
    document.documentElement.dataset.theme === "dark" ? "light" : "dark",
  );
$("menu-toggle").onclick = () => {
  $("menu-toggle").setAttribute(
    "aria-expanded",
    String(document.body.classList.toggle("menu-open")),
  );
  syncMenu();
};
window.addEventListener("resize", syncMenu);
document.addEventListener("keydown", (event) => {
  if (event.target.id === "chat-question" && event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!s.aiBusy && canOperate()) event.target.form.requestSubmit();
    return;
  }
  if (event.key === "Escape" && s.drawer && !$("dialog").open) {
    s.drawer = null;
    render();
    return;
  }
  if (event.key === "Escape" && document.body.classList.contains("menu-open")) {
    document.body.classList.remove("menu-open");
    $("menu-toggle").setAttribute("aria-expanded", "false");
    syncMenu();
    $("menu-toggle").focus();
  }
});
document.addEventListener("visibilitychange", () => {
  if (
    document.visibilityState === "visible" &&
    s.connected &&
    s.refreshSeconds &&
    !$("dialog").open &&
    !s.aiBusy
  )
    refresh();
});
window.addEventListener("hashchange", navigate);
navigate();
restoreSession();
