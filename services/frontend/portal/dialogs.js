import { request, canAdmin, state as s } from "./state.js";
import { escapeHTML as e } from "./core.mjs";
import { categories, targetKinds, kindOf, categoryOf, measurementHelp } from "./targets.mjs";

const dialog = document.getElementById("dialog");
let opener;
export function closeDialog() {
  dialog.close();
  (opener?.isConnected ? opener : document.getElementById("content")).focus({
    preventScroll: true,
  });
}
function submitting(button, busy) {
  dialog.setAttribute("aria-busy", String(busy));
  button.disabled = busy;
  dialog
    .querySelectorAll("[data-close-dialog]")
    .forEach((node) => (node.disabled = busy));
}
export function openDialog(title, body) {
  if (dialog.open) closeDialog();
  opener = document.activeElement;
  dialog.setAttribute("aria-busy", "false");
  dialog.innerHTML = `<div class="dialog-header"><h2 id="dialog-title">${e(title)}</h2><button class="icon-button" data-close-dialog aria-label="Đóng hộp thoại">×</button></div><div class="dialog-body">${body}</div>`;
  dialog
    .querySelectorAll("[data-close-dialog]")
    .forEach((b) => (b.onclick = closeDialog));
  dialog.showModal();
  dialog.querySelector("input,select,button[type=submit]")?.focus();
}
dialog.addEventListener("cancel", (event) => {
  if (dialog.getAttribute("aria-busy") === "true") event.preventDefault();
  else {
    event.preventDefault();
    closeDialog();
  }
});
dialog.addEventListener("keydown", (event) => {
  if (event.key !== "Tab") return;
  const nodes = [
    ...dialog.querySelectorAll(
      'button:not(:disabled),input:not(:disabled),select:not(:disabled),[tabindex="0"]',
    ),
  ].filter((node) => node.getClientRects().length);
  const first = nodes[0],
    last = nodes.at(-1);
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last?.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first?.focus();
  }
});
export function formError(text) {
  const node = dialog.querySelector(".form-error");
  node.textContent = text;
  node.hidden = false;
  node.focus();
}
export function deviceDialog(device, saved) {
  if (!canAdmin()) return;
  const d = device || {
    name: "",
    host: "",
    target_category: s.targetCategory || "services",
    target_kind: s.targetCategory === "infrastructure" ? "router" : "website",
    service_type: s.targetCategory === "infrastructure" ? "icmp" : "https",
    target_scope: s.targetCategory === "infrastructure" ? "network" : "public_web",
    port: s.targetCategory === "infrastructure" ? null : 443,
    path: "/",
    interval_seconds: 60,
    timeout_seconds: 10,
    enabled: true,
    authorized: false,
  };
  openDialog(
    device ? "Sửa mục tiêu giám sát" : "Thêm mục tiêu giám sát",
    `<p>Chọn loại mục tiêu, sau đó cấu hình phép đo và quyền giám sát.</p><form id="device-form"><h3 class="form-section">1. Phân loại &amp; nhận diện</h3><div class="form-grid"><label>Phân hệ<select name="target_category">${Object.entries(categories).map(([v, label]) => `<option value="${v}" ${categoryOf(d) === v ? "selected" : ""}>${e(label)}</option>`).join("")}</select></label><label>Loại mục tiêu<select name="target_kind">${Object.entries(targetKinds).filter(([,v]) => v[0] === categoryOf(d)).map(([v, [,label]]) => `<option value="${v}" ${kindOf(d) === v ? "selected" : ""}>${e(label)}</option>`).join("")}</select></label><label>Tên mục tiêu<input name="name" value="${e(d.name)}" required maxlength="120" pattern="[A-Za-z0-9][A-Za-z0-9 _.\\-]*"><span class="form-help">Chữ Latin không dấu, số, khoảng trắng, dấu . _ -</span></label><label>Địa chỉ IP / hostname<input name="host" value="${e(d.host)}" required maxlength="253" placeholder="portal.ut.edu.vn"><span class="form-help">Nhập hostname, không gồm https:// hoặc đường dẫn.</span></label></div><h3 class="form-section">2. Kết nối &amp; phép đo</h3><div class="form-grid"><label class="full">Phạm vi kết nối<select name="target_scope"><option value="public_web" ${d.target_scope === "public_web" ? "selected" : ""}>Website công khai trên Internet</option><option value="network" ${(d.target_scope || "network") === "network" ? "selected" : ""}>Mạng nội bộ đã được cấu hình</option></select><span class="form-help">Website công khai: lưu là có hiệu lực, chỉ kết nối IP Internet. Mạng nội bộ: dùng phạm vi mạng quản trị đã cấp.</span></label><label>Phép đo<select name="service_type">${[
      ["tcp", "TCP · Kiểm tra cổng"],
      ["icmp", "ICMP · Kiểm tra khả dụng"],
      ["dns", "DNS · Phân giải tên"],
      ["http", "HTTP · Dịch vụ web"],
      ["https", "HTTPS · Web bảo mật"],
      ["tls", "TLS · Chứng chỉ"],
    ]
      .map(
        ([v, t]) =>
          `<option value="${v}" ${d.service_type === v ? "selected" : ""}>${t}</option>`,
      )
      .join(
        "",
      )}</select></label><label>Cổng<input name="port" type="number" value="${d.port ?? ""}" min="1" max="65535"><span class="form-help">TCP/TLS bắt buộc cổng; HTTP(S)/DNS có mặc định.</span></label><label>Chu kỳ đo (giây)<input name="interval_seconds" type="number" value="${d.interval_seconds}" required min="5" max="86400"></label><label>Thời gian chờ (giây)<input name="timeout_seconds" type="number" value="${d.timeout_seconds}" required min="0.2" max="20" step="0.1"></label><label class="full">Đường dẫn / Tên DNS<input name="path" value="${e(d.path)}" required maxlength="256" pattern="/[^?#\\\\\\s]*"><span class="form-help">HTTP: /health · DNS: /ten-mien · Không dùng query, fragment hoặc dấu cách.</span></label></div><p id="measurement-help" class="measurement-help">${e(measurementHelp(d))}</p><h3 class="form-section">3. Quyền &amp; lịch giám sát</h3><div class="form-grid"><label class="check-field full"><input name="enabled" type="checkbox" ${d.enabled ? "checked" : ""}>Bật giám sát định kỳ</label><label class="check-field full"><input name="authorized" type="checkbox" ${d.authorized ? "checked" : ""}>Chủ sở hữu đã cho phép giám sát mục tiêu này</label></div><div class="form-error" role="alert" tabindex="-1" hidden></div><div class="dialog-actions"><button type="button" class="button" data-close-dialog>Hủy</button><button class="button primary" type="submit">${device ? "Lưu thay đổi" : "Thêm thiết bị"}</button></div></form>`,
  );
  const form = dialog.querySelector("form");
  const syncPort = () => {
    form.elements.port.required = ["tcp", "tls"].includes(
      form.elements.service_type.value,
    );
  };
  const syncScope = () => {
    const isPublic = form.elements.target_scope.value === "public_web";
    for (const option of form.elements.service_type.options) {
      option.disabled = isPublic && !["http", "https", "tls"].includes(option.value);
    }
    if (form.elements.service_type.selectedOptions[0]?.disabled) {
      form.elements.service_type.value = "https";
      form.elements.port.value = 443;
    }
    syncPort();
  };
  form.elements.target_scope.onchange = () => { syncScope(); syncHelp(); };
  const syncHelp = () => {
    const note = dialog.querySelector("#measurement-help");
    if (note) note.textContent = measurementHelp({ target_kind: form.elements.target_kind.value, service_type: form.elements.service_type.value, port:form.elements.port.value });
  };
  let previousKind = kindOf(d);
  const connectionDrafts = {};
  const syncKind = () => {
    const names = ['service_type', 'target_scope', 'port', 'path'];
    connectionDrafts[previousKind] = Object.fromEntries(names.map(name => [name, form.elements[name].value]));
    const kind = form.elements.target_kind.value;
    const [, , protocol, port] = targetKinds[kind];
    const draft = connectionDrafts[kind];
    if (draft) {
      for (const name of names) form.elements[name].value = draft[name];
    } else {
      form.elements.service_type.value = protocol;
      form.elements.port.value = port ?? "";
      // Business classification never expands public-web connection permission.
      if (!["http", "https", "tls"].includes(protocol)) form.elements.target_scope.value = "network";
    }
    previousKind = kind;
    syncScope();
    syncHelp();
  };
  form.elements.target_category.onchange = () => {
    const category = form.elements.target_category.value;
    form.elements.target_kind.innerHTML = Object.entries(targetKinds).filter(([,v]) => v[0] === category)
      .map(([v, [,label]]) => `<option value="${v}">${e(label)}</option>`).join("");
    syncKind();
  };
  form.elements.target_kind.onchange = syncKind;
  form.elements.service_type.onchange = () => { syncPort(); syncHelp(); };
  form.elements.port.oninput = syncHelp;
  syncScope();
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (!canAdmin()) return;
    const button = form.querySelector("[type=submit]");
    submitting(button, true);
    const data = Object.fromEntries(new FormData(form));
    data.port = data.port ? Number(data.port) : null;
    data.interval_seconds = Number(data.interval_seconds);
    data.timeout_seconds = Number(data.timeout_seconds);
    data.authorized = form.elements.authorized.checked;
    data.enabled = form.elements.enabled.checked;
    try {
      await request("/devices" + (device ? "/" + device.id : ""), {
        method: device ? "PUT" : "POST",
        body: JSON.stringify(data),
      });
      closeDialog();
      await saved(
        device
          ? "Đã cập nhật thiết bị."
          : "Đã thêm thiết bị. Chờ worker hoặc chạy kiểm tra để có phép đo đầu tiên.",
      );
    } catch (error) {
      if (dialog.open) formError(error.message);
    } finally {
      submitting(button, false);
    }
  };
}

export function confirmDialog(title, description, label, run, danger = false) {
  openDialog(
    title,
    `<p>${e(description)}</p><form><div class="form-error" role="alert" tabindex="-1" hidden></div><div class="dialog-actions"><button type="button" class="button" data-close-dialog>Hủy</button><button class="button ${danger ? "danger" : "primary"}" type="submit">${e(label)}</button></div></form>`,
  );
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const button = event.target.querySelector("[type=submit]");
    submitting(button, true);
    try {
      await run();
      closeDialog();
    } catch (error) {
      formError(error.message);
    } finally {
      submitting(button, false);
    }
  };
}
