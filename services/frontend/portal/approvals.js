import {state as s,canAdmin,request} from './state.js';
import {escapeHTML as e} from './core.mjs';
import {openDialog,closeDialog,formError} from './dialogs.js';
import {approvalReview,approvalTarget} from './approval-view.mjs';

export async function loadProposals(older=false){
  if(!canAdmin())return;
  const csrf=s.csrf, username=s.username;
  try{
    const cursor=older&&s.approvalNext?`?before=${encodeURIComponent(s.approvalNext)}`:'';
    const data=await request('/agent/proposals'+cursor);
    if(!canAdmin()||s.csrf!==csrf||s.username!==username)return;
    s.proposals=older?[...s.proposals,...data.records.filter(row=>!s.proposals.some(old=>old.id===row.id))]:data.records;
    s.approvalNext=data.next_before;
    s.approvalError='';
  }catch(error){
    if(s.csrf===csrf&&s.username===username)s.approvalError=error.message;
  }
}

export function approvalDialog(row,decision,saved){
  if(!canAdmin()||!s.csrf)return;
  const approve=decision==='approve';
  const destructive=approve&&row.action==='device.delete';
  openDialog(approve?'Xem xét & phê duyệt':'Từ chối đề xuất',
    `<div class="approval-confirmation"><div class="approval-confirm-heading"><p class="approval-action">${e(row.label)}</p><h3>${e(approvalTarget(row))}</h3><p>${e(row.reason)}</p></div>
    <div class="approval-confirm-review">${approvalReview(row)}</div>
    <form id="agent-approval-form" class="approval-auth"><h3>${approve?'Xác nhận thực hiện':'Xác nhận từ chối'}</h3>
    <p id="approval-auth-help">${approve?'Nhập mật khẩu của bạn để duyệt đúng thao tác bên trên.':'Đề xuất này sẽ bị từ chối và không được thực hiện.'} Đề xuất hết hạn hoặc dữ liệu đã đổi sẽ bị chặn.</p>
    <label>Mật khẩu quản trị viên<input name="password" type="password" required maxlength="256" autocomplete="current-password" aria-describedby="approval-auth-help"></label>
    ${approve&&row.action==='user.create'?'<label>Mật khẩu ban đầu cho tài khoản mới<input name="new_user_password" type="password" required minlength="12" maxlength="256" autocomplete="new-password"></label>':''}
    <div class="form-error" role="alert" tabindex="-1" hidden></div>
    <div class="dialog-actions"><button type="button" class="button" data-close-dialog>Quay lại</button><button type="submit" class="button ${destructive?'danger':approve?'primary':''}">${destructive?'Xác nhận xóa':approve?'Phê duyệt & thực hiện':'Xác nhận từ chối'}</button></div></form></div>`);
  const dialog=document.getElementById('dialog');
  document.getElementById('agent-approval-form').onsubmit=async event=>{
    event.preventDefault();
    const form=event.target, buttons=[...dialog.querySelectorAll('button')];
    const body={digest:row.digest,...Object.fromEntries(new FormData(form))};
    const submit=form.querySelector('button[type=submit]'),label=submit.textContent;
    submit.textContent='Đang xử lý…';
    buttons.forEach(button=>button.disabled=true);
    dialog.setAttribute('aria-busy','true');
    try{
      const result=await request(`/agent/proposals/${encodeURIComponent(row.id)}/${decision}`,{
        method:'POST',body:JSON.stringify(body),signal:AbortSignal.timeout(60000)});
      form.reset();closeDialog();
      await saved(result.status==='failed'?`Thao tác thất bại: ${result.error}`:
        result.status==='rejected'?'Đã từ chối đề xuất.':'Đã phê duyệt và thực hiện.');
    }catch(error){formError(error.message);}
    finally{
      body.password='';body.new_user_password='';
      if(form.isConnected)form.querySelectorAll('input[type=password]').forEach(input=>input.value='');
      buttons.forEach(button=>button.disabled=false);dialog.setAttribute('aria-busy','false');
      submit.textContent=label;
    }
  };
}
