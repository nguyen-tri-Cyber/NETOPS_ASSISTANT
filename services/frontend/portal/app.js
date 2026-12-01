import {
  state as s,
  request,
  requestList,
  canAdmin,
  canOperate,
} from "./state.js";
import { formatTime, csvCell, empty, labels, deviceState } from "./core.mjs";
import {
  overviewView,
  devicesView,
  reportsView,
  setupView,
} from "./network-views.js";
import { incidentsView, notificationsView, aiView } from "./incident-views.js";
import { settingsView } from "./settings-views.js";
import { deviceDialog, confirmDialog } from "./dialogs.js";
import {
  loadMonitoringWorkspace,
  monitoringWorkspace,
  runDiagnostic,
} from "./monitoring-workspace.js";
import { createUserDialog } from "./user-management.js";
import {
  loadHistory,
  loadEvidence,
  diagnose,
  stopAI,
  invalidateRequests,
} from "./data.js";

const $ = (id) => document.getElementById(id);
const pages = {
  overview: [
    "Tổng quan",
    "Nắm bắt sức khỏe mạng và những việc cần ưu tiên.",
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    overviewView,
  ],
  devices: [
    "Thiết bị",
    "Quản lý thiết bị và phạm vi giám sát được cấp phép.",
    "M3 4h18v6H3z M3 14h18v6H3z M6 7h.01 M6 17h.01",
    devicesView,
  ],
  monitoring: [
    "Giám sát mạng",
    "Theo dõi phép đo và lịch sử độ trễ của từng thiết bị.",
    "M2 12h4l3-8 6 16 3-8h4",
    monitoringWorkspace,
  ],
  incidents: [
    "Sự cố",
    "Tiếp nhận, đối chiếu bằng chứng và phân tích sự cố.",
    "M12 3 2 21h20L12 3z M12 9v4 M12 17h.01",
    incidentsView,
  ],
  ai: [
    "Trợ lý AI",
    "Phân tích dựa trên bằng chứng đã đo và lưu trữ.",
    "M12 3v4 M12 17v4 M3 12h4 M17 12h4 M8 8l8 8 M8 16l8-8",
    aiView,
  ],
  notifications: [
    "Thông báo",
    "Theo dõi trạng thái gửi và lịch sử thông báo.",
    "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M9 21h6",
    notificationsView,
  ],
  reports: [
    "Báo cáo",
    "Tổng hợp dữ liệu vận hành và xuất báo cáo theo phạm vi đã tải.",
    "M4 3h12l4 4v14H4z M8 16v-4 M12 16V8 M16 16v-6",
    reportsView,
  ],
  settings: [
    "Cài đặt",
    "Quản lý phiên kết nối, tùy chọn hiển thị và quyền truy cập.",
    "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2",
    settingsView,
  ],
};
let pollTimer,
  toastTimer,
  sessionVersion = 0;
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
function render() {
  const active = document.activeElement;
  const activeId = $("view").contains(active) ? active.id : null;
  $("login-screen").hidden = s.connected;
  $("app-shell").hidden = !s.connected;
  const page = pages[s.page];
  $("page-title").textContent = page[0];
  $("breadcrumb").textContent = page[0];
  $("page-description").textContent = page[1];
  $("navigation").innerHTML = Object.entries(pages)
    .map(
      ([key, [name, , path]]) =>
        `<a class="nav-item" href="#${key}" ${key === s.page ? 'aria-current="page"' : ""}><svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>${name}${key === "incidents" && s.loaded && s.incidents.some((i) => !i.recovered_at) ? `<span class="nav-count">${s.incidents.filter((i) => !i.recovered_at).length}</span>` : ""}</a>`,
    )
    .join("");
  $("refresh").disabled = !s.connected || s.busy;
  $("refresh").textContent = s.busy ? "Đang đồng bộ…" : "↻ Làm mới";
  $("add-device").hidden = !canAdmin();
  $("role-chip").hidden = !s.role;
  $("role-chip").textContent = s.role?.toUpperCase() || "";
  $("connect-button").textContent = "Đăng xuất";
  $("updated-at").textContent = s.updated
    ? "Đồng bộ " + new Date(s.updated).toLocaleTimeString("vi-VN")
    : "Chưa đồng bộ";
  $("view").setAttribute("aria-busy", String(s.busy && !s.loaded));
  if (s.page === "settings") $("view").innerHTML = page[3]();
  else if (!s.connected) $("view").innerHTML = setupView();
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
  else $("view").innerHTML = page[3]();
  const themeSelect = $("theme-select");
  if (themeSelect) themeSelect.value = theme;
  if (activeId) $(activeId)?.focus({ preventScroll: true });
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
async function refresh() {
  if (!s.connected || s.busy) return;
  const version = sessionVersion;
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
    if (s.selected && !devices.some((d) => String(d.id) === s.selected)) {
      s.selected = "";
      s.checks = [];
      s.metrics = [];
    }
    connection(s.mode === "lab" ? "Đã kết nối · Lab" : "Đã kết nối", "live");
    message();
    if (s.page === "monitoring") {
      if (s.monitoringTab === "history" && s.selected)
        await loadHistory(render);
      else if (s.monitoringTab !== "history")
        await loadMonitoringWorkspace(render);
    }
    if (s.page === "settings" && canAdmin()) await loadAudit();
  } catch (error) {
    if (version !== sessionVersion) return;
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
      schedulePoll();
    }
  }
}
async function loadAudit() {
  if (!canAdmin()) return;
  const version = sessionVersion;
  try {
    const rows = await requestList("/audit");
    const users = await requestList("/users");
    if (version === sessionVersion) {
      s.audit = rows;
      s.users = users;
      s.auditError = "";
    }
  } catch (error) {
    if (version === sessionVersion) s.auditError = error.message;
  }
}
function disconnect() {
  sessionVersion++;
  clearTimeout(pollTimer);
  invalidateRequests();
  Object.assign(s, {
    token: "",
    csrf: "",
    username: "",
    monitoringTab: "history",
    diagnostics: [],
    diagnosticBusy: false,
    diagnosticError: "",
    topology: null,
    telemetry: null,
    observabilityError: "",
    services: null,
    users: [],
    aiQuestion: "",
    aiTools: [],
    aiUsage: null,
    aiContext: null,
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
    auditError: "",
    checks: [],
    metrics: [],
    selected: "",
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
  s.page = Object.hasOwn(pages, key) ? key : "overview";
  document.body.classList.remove("menu-open");
  $("menu-toggle").setAttribute("aria-expanded", "false");
  if (s.page !== "ai" && s.aiBusy) stopAI();
  render();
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

async function action(name, id) {
  const d = s.devices.find((x) => x.id === Number(id));
  if (name === "connect") return logout();
  if (name === "disconnect") {
    await logout();
    return;
  }
  if (name === "refresh") return refresh();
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
        await saved("Đã xóa thiết bị.");
      },
      true,
    );
  if (name === "history" && d) {
    s.selected = String(d.id);
    s.monitoringTab = "history";
    go("monitoring");
    return loadHistory(render);
  }
  if (name === "evidence" && d) {
    go("ai");
    return loadEvidence(d.id, null, render);
  }
  if (name === "incident") {
    const i = s.incidents.find((x) => x.id === Number(id));
    if (!i)
      throw Error(
        "Sự cố này không nằm trong 500 bản ghi gần nhất hoặc đã bị xóa.",
      );
    go("ai");
    return loadEvidence(i.device_id, i, render);
  }
  if (name === "check" && d && canOperate())
    return confirmDialog(
      "Chạy phép kiểm tra",
      `Gửi một phép kiểm tra thực tế tới ${d.name}. Kết quả được lưu vào lịch sử và có thể thay đổi trạng thái sự cố.`,
      "Chạy kiểm tra",
      async () => {
        await request(`/devices/${d.id}/check`, { method: "POST" });
        await saved("Đã hoàn thành và lưu phép kiểm tra.");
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
      "Dịch vụ",
      "Trạng thái",
      "Sự cố mở",
      "Sự cố đã phục hồi",
    ],
    ...s.devices.map((d) => [
      d.name,
      d.host,
      d.service_type,
      labels[deviceState(d)] || deviceState(d),
      s.incidents.filter((i) => i.device_id === d.id && !i.recovered_at).length,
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
  if (event.target.id === "device-status") {
    s.deviceStatus = value;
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
