import {state as s,request,canAdmin} from './state.js';
import {escapeHTML as e} from './core.mjs';
import {openDialog,closeDialog} from './dialogs.js';

export function labForm(id,run,saved){
  const form=document.getElementById(id),dialog=document.getElementById('dialog'),username=s.username;
  form.onsubmit=async event=>{
    event.preventDefault();if(!canAdmin()||s.username!==username||form.dataset.busy)return;
    form.dataset.busy='true';dialog.setAttribute('aria-busy','true');
    const submit=form.querySelector('[type=submit]');submit.disabled=true;
    try{await run(form);if(s.connected&&s.username===username){closeDialog();await saved();}}
    catch(error){if(s.connected&&s.username===username)form.querySelector('[role=alert]').textContent=error.message;}
    finally{delete form.dataset.busy;dialog.setAttribute('aria-busy','false');submit.disabled=false;}
  };
}

export function bindingRetirementDialog(asset, saved) {
  if (!canAdmin() || !asset?.can_retire_binding) return;
  const {ip, ip_observed_at: observedAt} = asset.latest;
  openDialog('Kết thúc liên kết IP–MAC', `<form id="binding-retirement-form">
    <p>Thiết bị #${asset.id} · IP <strong>${e(ip)}</strong> · MAC <strong>${e(asset.mac)}</strong></p>
    <p class="measurement-help">Hệ thống giữ lịch sử và chặn giám sát theo liên kết cũ. Để đăng ký máy thay thế, bổ sung bằng chứng IP–MAC mới trong Kiểm kê.</p>
    <label>Lý do<textarea name="reason" required maxlength="240" rows="3"></textarea></label>
    <label><input name="confirmed" type="checkbox" required> Tôi đã đối chiếu nguồn DHCP hoặc ARP và xác nhận máy cũ đã rời IP này.</label>
    <p class="notice error" role="alert"></p>
    <div class="dialog-actions"><button class="button primary" type="submit">Xác nhận kết thúc liên kết</button></div>
  </form>`);
  labForm('binding-retirement-form', form => request(`/inventory/${asset.id}/identity/retire-binding`, {
    method: 'POST',
    body: JSON.stringify({ip, observed_at: observedAt, reason: form.elements.reason.value.trim(),
      confirmed: form.elements.confirmed.checked}),
  }), saved);
}

export function roomDialog(room,saved){
  if(!canAdmin())return;
  const cfg=room||{name:'',location:'',expected_count:0,switch_id:null,port_indexes:[],uplink_indexes:[],archived:false};
  const switches=s.devices.filter(d=>d.target_kind==='switch'&&d.target_scope==='network');
  openDialog(room?'Sửa phòng máy':'Thêm phòng máy',`<form id="lab-room-form"><div class="form-grid"><label>Tên phòng<input name="name" required maxlength="120" value="${e(cfg.name)}"></label><label>Vị trí<input name="location" maxlength="240" value="${e(cfg.location)}"></label><label>Số máy dự kiến<input name="expected_count" type="number" min="0" max="1000" step="1" required value="${cfg.expected_count}"></label><label>Switch phụ trách<select name="switch_id"><option value="">Chưa chọn</option>${switches.map(d=>`<option value="${d.id}" ${d.id===cfg.switch_id?'selected':''}>${e(d.name)} · ${e(d.host)}</option>`).join('')}</select></label><label>ifIndex cổng phục vụ phòng<input name="port_indexes" value="${e(cfg.port_indexes.join(','))}" placeholder="Các số ngăn cách bằng dấu phẩy"></label><label>ifIndex uplink<input name="uplink_indexes" value="${e(cfg.uplink_indexes.join(','))}" placeholder="Các số ngăn cách bằng dấu phẩy"></label></div><p class="measurement-help">Để trống cổng phục vụ nếu switch dành riêng cho phòng. Khi switch phục vụ nhiều phòng, khai báo cổng để giảm đề xuất mơ hồ. Uplink không được dùng để phân phòng.</p><label><input name="archived" type="checkbox" ${cfg.archived?'checked':''}> Lưu trữ phòng (giữ nguyên thiết bị và lịch sử)</label><p class="notice error" role="alert"></p><div class="dialog-actions"><button class="button primary" type="submit">Lưu phòng máy</button></div></form>`);
  labForm('lab-room-form',async form=>{
    const value=name=>form.elements.namedItem(name).value;
    const ports=name=>{const raw=value(name).trim();if(!raw)return [];const values=raw.split(',').map(v=>Number(v.trim()));if(values.some(v=>!Number.isInteger(v)||v<1))throw new Error('ifIndex phải là số nguyên dương.');return values;};
    const data={name:value('name'),location:value('location'),expected_count:Number(value('expected_count')),switch_id:Number(value('switch_id'))||null,port_indexes:ports('port_indexes'),uplink_indexes:ports('uplink_indexes'),archived:form.elements.archived.checked};
    await request('/lab/rooms'+(room?'/'+room.id:''),{method:room?'PUT':'POST',body:JSON.stringify(data)});
  },saved);
}

export function assignmentDialog(assets,rooms,saved,preferred=null){
  if(!canAdmin()||!assets.length)return;
  openDialog('Gán thiết bị vào phòng máy',`<form id="lab-assignment-form"><p>${assets.length} thiết bị được chọn. Gán phòng sẽ không tự đăng ký hoặc cấp quyền giám sát.</p><div class="lab-assignment-list">${assets.map(a=>`<p>#${a.id} · ${e(a.hostname||a.latest?.hostname||a.ip||a.latest?.ip||'Chưa rõ IP')} · ${e(a.mac||'Chưa rõ MAC')}</p>`).join('')}</div><label>Phòng máy<select name="room_id" required><option value="">Chọn phòng máy</option>${rooms.filter(r=>!r.archived).map(r=>`<option value="${r.id}" ${r.id===preferred?'selected':''}>${e(r.name)} · ${e(r.location)}</option>`).join('')}</select></label><label><input name="replace_existing" type="checkbox"> Cho phép chuyển các thiết bị đang thuộc phòng khác</label><label><input name="confirmed" type="checkbox" required> Tôi xác nhận danh sách thiết bị và phòng đã chọn.</label><p class="notice error" role="alert"></p><div class="dialog-actions"><button class="button primary" type="submit">Xác nhận gán phòng</button></div></form>`);
  labForm('lab-assignment-form',form=>request(`/lab/rooms/${Number(form.elements.room_id.value)}/assignments`,{method:'POST',body:JSON.stringify({confirmed:form.elements.confirmed.checked,replace_existing:form.elements.replace_existing.checked,asset_ids:assets.map(a=>a.id)})}),saved);
}

export function identityDialog(asset,saved){
  if(!canAdmin() || asset.binding_ended_at)return;
  const ip=asset.ip||asset.latest?.ip,revision=asset.identity_revision;
  openDialog('Xác nhận lại định danh thiết bị',`<form id="lab-identity-form"><p>Thiết bị #${asset.id} · MAC <strong>${e(asset.mac||'Chưa xác định')}</strong></p><dl class="lab-identity-summary"><dt>IP đã đăng ký</dt><dd>${e(asset.monitoring_host||'Chưa rõ')}</dd><dt>IP mới quan sát</dt><dd>${e(ip||'Chưa rõ')}</dd><dt>Phiên bản định danh</dt><dd>${e(revision)}</dd></dl><p>Chỉ xác nhận khi đã đối chiếu đúng máy. Hệ thống kiểm tra lại bằng chứng mới và xung đột. Sau xác nhận, trạng thái chờ phép đo mới; lịch sử cũ vẫn được lưu.</p><label><input name="confirmed" type="checkbox" required> Tôi đã đối chiếu MAC/IP và xác nhận giám sát máy này tại IP mới.</label><p class="notice error" role="alert"></p><div class="dialog-actions"><button class="button primary" type="submit">Xác nhận định danh</button></div></form>`);
  labForm('lab-identity-form',form=>request(`/inventory/${asset.id}/identity/confirm`,{method:'POST',body:JSON.stringify({confirmed:form.elements.confirmed.checked,expected_revision:revision,ip})}),saved);
}
