import { request, canAdmin } from "./state.js";
import { escapeHTML as e } from "./core.mjs";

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
export function connectDialog(connect) {
  openDialog(
    "Kết nối hệ thống",
    `<p>Nhập token được quản trị viên cấp. Hệ thống tự xác định vai trò; token không được lưu vào trình duyệt.</p><form id="connection-form"><label>API token<input name="token" type="password" required autocomplete="off" spellcheck="false" placeholder="Nhập token của bạn"></label><div class="form-error" role="alert" tabindex="-1" hidden></div><div class="dialog-actions"><button type="button" class="button" data-close-dialog>Hủy</button><button class="button primary" type="submit">Kết nối</button></div></form>`,
  );
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.target,
      button = form.querySelector("[type=submit]");
    submitting(button, true);
    button.textContent = "Đang xác thực…";
    try {
      await connect(form.elements.token.value.trim());
      closeDialog();
    } catch (error) {
      formError(error.message);
    } finally {
      submitting(button, false);
      button.textContent = "Kết nối";
    }
  };
}

export function deviceDialog(device, saved) {
  if (!canAdmin()) return;
  const d = device || {
    name: "",
    host: "",
    service_type: "tcp",
    port: "",
    path: "/",
    interval_seconds: 60,
    timeout_seconds: 3,
    enabled: true,
    authorized: false,
  };
  openDialog(
    device ? "Sửa thiết bị" : "Thêm thiết bị",
    `<p>Khai báo đích được phép giám sát. Backend kiểm tra dải mạng trước khi gửi phép đo.</p><form id="device-form"><div class="form-grid"><label>Tên thiết bị<input name="name" value="${e(d.name)}" required maxlength="120" pattern="[A-Za-z0-9][A-Za-z0-9 _.\\-]*"><span class="form-help">Chữ Latin không dấu, số, khoảng trắng, dấu . _ -</span></label><label>Địa chỉ IP / hostname<input name="host" value="${e(d.host)}" required maxlength="253" placeholder="Địa chỉ thiết bị được phép"></label><label>Dịch vụ<select name="service_type">${[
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
      )}</select></label><label>Cổng<input name="port" type="number" value="${d.port ?? ""}" min="1" max="65535"><span class="form-help">TCP/TLS bắt buộc cổng; HTTP(S)/DNS có mặc định.</span></label><label>Chu kỳ đo (giây)<input name="interval_seconds" type="number" value="${d.interval_seconds}" required min="5" max="86400"></label><label>Thời gian chờ (giây)<input name="timeout_seconds" type="number" value="${d.timeout_seconds}" required min="0.2" max="20" step="0.1"></label><label class="full">Đường dẫn / Tên DNS<input name="path" value="${e(d.path)}" required maxlength="256" pattern="/[^?#\\\\\\s]*"><span class="form-help">HTTP: /health · DNS: /ten-mien · Không dùng query, fragment hoặc dấu cách.</span></label><label class="check-field full"><input name="enabled" type="checkbox" ${d.enabled ? "checked" : ""}>Bật giám sát định kỳ</label><label class="check-field full"><input name="authorized" type="checkbox" ${d.authorized ? "checked" : ""}>Chủ sở hữu đã cho phép giám sát thiết bị này</label></div><div class="form-error" role="alert" tabindex="-1" hidden></div><div class="dialog-actions"><button type="button" class="button" data-close-dialog>Hủy</button><button class="button primary" type="submit">${device ? "Lưu thay đổi" : "Thêm thiết bị"}</button></div></form>`,
  );
  const form = dialog.querySelector("form");
  const syncPort = () => {
    form.elements.port.required = ["tcp", "tls"].includes(
      form.elements.service_type.value,
    );
  };
  form.elements.service_type.onchange = syncPort;
  syncPort();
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
