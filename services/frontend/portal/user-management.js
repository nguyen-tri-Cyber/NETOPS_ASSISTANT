import { request } from "./state.js";
import { openDialog, closeDialog, formError } from "./dialogs.js";

export function createUserDialog(saved) {
  openDialog(
    "Cấp tài khoản",
    `<p>Mật khẩu tối thiểu 12 ký tự. Vai trò được kiểm tra ở backend.</p><form id="user-form"><div class="form-grid"><label class="full">Tên đăng nhập<input name="username" required minlength="3" maxlength="80" pattern="[a-zA-Z0-9_.\\-]+" autocomplete="off"></label><label class="full">Mật khẩu ban đầu<input name="password" type="password" required minlength="12" maxlength="256" autocomplete="new-password"></label><label class="full">Vai trò<select name="role"><option value="viewer">Viewer · Chỉ đọc</option><option value="operator">Operator · Vận hành</option><option value="admin">Admin · Quản trị</option></select></label></div><div class="form-error" role="alert" hidden tabindex="-1"></div><div class="dialog-actions"><button class="button" type="button" data-close-dialog>Hủy</button><button class="button primary" type="submit">Cấp tài khoản</button></div></form>`,
  );
  document.getElementById("user-form").onsubmit = async (event) => {
    event.preventDefault();
    const button = event.target.querySelector("[type=submit]");
    button.disabled = true;
    try {
      await request("/users", {
        method: "POST",
        body: JSON.stringify(Object.fromEntries(new FormData(event.target))),
      });
      closeDialog();
      await saved();
    } catch (error) {
      formError(error.message);
    } finally {
      button.disabled = false;
    }
  };
}
