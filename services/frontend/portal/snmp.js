import {state as s,request,canAdmin} from './state.js';
import {escapeHTML as e} from './core.mjs';
import {openDialog,closeDialog} from './dialogs.js';
import {snmpMarkup} from './snmp-view.mjs';

let version=0;
export function invalidateSnmp() { version++; }
export function snmpView() {
  return snmpMarkup(s.devices.find(d=>d.id===s.snmpDevice),s.snmpData,
    {admin:canAdmin(),error:s.snmpError,loading:s.snmpLoading,selectedPort:s.snmpPort});
}
export async function snmpAction(name,id,render) {
  if(name==='snmp-port') {s.snmpPort=Number(id);render();return;}
  if(name==='snmp-config') return config(Number(id),render);
  const did=Number(id), ticket=++version, username=s.username;
  s.snmpDevice=did;s.snmpError='';s.snmpLoading=true;
  if(name==='snmp') {s.snmpData=null;s.snmpPort=null;location.hash='snmp';}
  render();
  try {
    const old=name==='snmp-older'?s.snmpData:null;
    const data=await request(`/devices/${did}/snmp?limit=20${old?.next_before_id?'&before_id='+old.next_before_id:''}`);
    if(ticket!==version||!s.connected||s.username!==username)return;
    s.snmpData=old?{...data,snapshots:[...old.snapshots,...data.snapshots].slice(0,500)}:data;
  } catch(error) {if(ticket===version)s.snmpError=error.message;}
  finally {if(ticket===version){s.snmpLoading=false;render();}}
}
async function config(id,render) {
  if(!canAdmin())return;
  const cfg=await request(`/devices/${id}/snmp/config`)||{version:'3',context_name:'',secret_ref:'',port:161,interval_seconds:60,timeout_seconds:2,deadline_seconds:12,max_rows:4096,enabled:true,watched_interfaces:[],room:''};
  openDialog('Cấu hình SNMP chỉ đọc',`<p>Ưu tiên SNMPv3 authPriv (SHA256 / AES128). Admin chuẩn bị secret trên server; không nhập mật khẩu/community tại trình duyệt.</p><form id="snmp-form"><div class="form-grid"><label>Phiên bản<select name="version"><option value="3" ${cfg.version==='3'?'selected':''}>SNMPv3 · authPriv</option><option value="2c" ${cfg.version==='2c'?'selected':''}>SNMPv2c · Không mã hóa đường truyền</option></select></label><label>SNMPv3 context (thường để trống)<input name="context_name" maxlength="64" value="${e(cfg.context_name||'')}"></label><label>Tên tham chiếu secret<input name="secret_ref" required pattern="[A-Za-z0-9_-]{1,64}" value="${e(cfg.secret_ref)}" autocomplete="off"></label>${[['port','Cổng UDP',1,65535],['interval_seconds','Chu kỳ SNMP (giây)',15,86400],['timeout_seconds','Timeout mỗi request (giây)',1,5],['deadline_seconds','Giới hạn cả lần thu thập (giây)',5,60],['max_rows','Giới hạn hàng mỗi bảng',1,16384]].map(([key,label,min,max])=>`<label>${label}<input name="${key}" type="number" required min="${min}" max="${max}" value="${cfg[key]}"></label>`).join('')}<label>Phòng máy<input name="room" maxlength="120" value="${e(cfg.room||'')}"></label><label class="full">ifIndex cần cảnh báo (cách nhau dấu phẩy)<input name="watched_interfaces" value="${e(cfg.watched_interfaces.join(', '))}" placeholder="1, 24"><span class="form-help">Chỉ chọn uplink/cổng cần theo dõi. Cổng bỏ trống không tạo cảnh báo.</span></label><label><input name="enabled" type="checkbox" ${cfg.enabled?'checked':''}> Bật polling</label></div><p id="snmp-feedback" role="status" aria-live="polite"></p><div class="dialog-actions"><button type="button" class="button" id="snmp-test">Kiểm tra kết nối</button><button type="submit" class="button primary">Kiểm tra &amp; lưu</button></div></form>`);
  const form=document.getElementById('snmp-form'),feedback=document.getElementById('snmp-feedback');
  const run=async save=>{
    if(!form.reportValidity())return;
    const payload=Object.fromEntries(new FormData(form));
    for(const key of ['port','interval_seconds','timeout_seconds','deadline_seconds','max_rows'])payload[key]=Number(payload[key]);
    payload.enabled=form.elements.enabled.checked;
    payload.watched_interfaces=payload.watched_interfaces.split(/[\s,]+/).filter(Boolean).map(Number);
    payload.room=payload.room||null;
    form.querySelectorAll('button').forEach(b=>b.disabled=true);
    const dialog=document.getElementById('dialog');
    dialog.setAttribute('aria-busy','true');
    dialog.querySelectorAll('[data-close-dialog]').forEach(b=>b.disabled=true);
    feedback.textContent='Đang kiểm tra SNMP…';
    try {
      await request(`/devices/${id}/snmp/${save?'config':'test'}`,{method:save?'PUT':'POST',body:JSON.stringify(payload),signal:AbortSignal.timeout(70000)});
      if(save){closeDialog();await snmpAction('snmp-refresh',id,render);}
      else feedback.textContent='Kết nối SNMP thành công. Chưa lưu cấu hình.';
    } catch(error){feedback.textContent=error.message;}
    finally{form.querySelectorAll('button').forEach(b=>b.disabled=false);dialog.setAttribute('aria-busy','false');dialog.querySelectorAll('[data-close-dialog]').forEach(b=>b.disabled=false);}
  };
  form.onsubmit=event=>{event.preventDefault();void run(true);};
  document.getElementById('snmp-test').onclick=()=>void run(false);
}
