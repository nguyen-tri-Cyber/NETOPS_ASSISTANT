import {state as s,request,canAdmin} from './state.js';
import {escapeHTML as e} from './core.mjs';
import {openDialog,closeDialog} from './dialogs.js';

function bindForm(id,run,saved) {
  const form=document.getElementById(id),dialog=document.getElementById('dialog');
  const username=s.username;
  form.onsubmit=async event=>{
    event.preventDefault();if(!canAdmin()||s.username!==username)return;
    const controls=[...dialog.querySelectorAll('button,input,select,textarea')];
    dialog.setAttribute('aria-busy','true');controls.forEach(x=>x.disabled=true);
    try {await run(form);if(s.connected&&s.username===username){closeDialog();await saved();}}
    catch(error){form.querySelector('[role=alert]').textContent=error.message;}
    finally{dialog.setAttribute('aria-busy','false');controls.forEach(x=>x.disabled=false);}
  };
}

export function scopeDialog(scope,saved) {
  if(!canAdmin())return;
  const cfg=scope||{name:'',cidr:'',enabled:true,interval_seconds:3600,concurrency:8,timeout_seconds:1,reverse_dns:true,network_context:'physical_lan',switch_ids:[],uplinks:{}};
  const sources=s.devices.filter(d=>d.enabled&&d.authorized&&['router','switch'].includes(d.target_kind)&&d.target_scope==='network');
  openDialog(scope?'Cấu hình Network Discovery':'Cho phép một dải mạng mới',`<p>Lưu dải mạng đã bật sẽ cho phép Worker tự động quét theo lịch. CIDR phải nằm trong ALLOWED_NETWORKS của server. Thiết bị phát hiện được chưa có quyền Monitoring.</p><form id="scope-form"><div class="form-grid"><label>Tên phạm vi<input name="name" required maxlength="120" pattern="[A-Za-z0-9][A-Za-z0-9 _.\\-]*" value="${e(cfg.name)}"></label><label>IPv4 CIDR · tối đa 1024 địa chỉ<input name="cidr" required ${scope?'readonly':''} value="${e(cfg.cidr)}" placeholder="Nhập dải mạng được quản trị viên cho phép"></label><label>Loại mạng<select name="network_context"><option value="physical_lan" ${cfg.network_context==='physical_lan'?'selected':''}>LAN vật lý</option><option value="test_network" ${cfg.network_context==='test_network'?'selected':''}>Mạng kiểm thử / loopback / container</option></select></label>${[['interval_seconds','Chu kỳ quét (giây)',300,604800,1],['concurrency','Số phép dò đồng thời',1,32,1],['timeout_seconds','Timeout ICMP (giây)',.2,3,.1]].map(([key,label,min,max,step])=>`<label>${label}<input name="${key}" type="number" required min="${min}" max="${max}" step="${step}" value="${cfg[key]}"></label>`).join('')}<label><input name="enabled" type="checkbox" ${cfg.enabled?'checked':''}> Cho phép quét tự động và thủ công</label><label><input name="reverse_dns" type="checkbox" ${cfg.reverse_dns?'checked':''}> Đọc PTR DNS (không suy ra hostname)</label></div><h3>Nguồn bảng ARP / MAC từ SNMP</h3><p>Chỉ chọn router/switch đã kiểm tra và lưu cấu hình SNMP. Tối đa 16 nguồn. LLDP được dùng để loại cổng kết nối thiết bị mạng; bổ sung ifIndex uplink đã xác minh bên dưới.</p>${sources.length?sources.map(d=>`<div class="discovery-source"><label><input name="switch_ids" type="checkbox" value="${d.id}" ${cfg.switch_ids?.includes(d.id)?'checked':''}> ${e(d.name)} · ${e(d.host)} (#${d.id})</label><label>ifIndex uplink đã xác minh · cách nhau dấu phẩy<input name="uplinks-${d.id}" value="${e((cfg.uplinks?.[d.id]||[]).join(','))}"></label></div>`).join(''):'<p>Chưa có router/switch đủ điều kiện. Có thể quét ICMP/PTR và nhập bằng chứng ARP/DHCP sau.</p>'}<p role="alert" class="notice error"></p><div class="dialog-actions"><button type="submit" class="button primary">Lưu phạm vi được cho phép</button></div></form>`);
  bindForm('scope-form',async form=>{
    const value=name=>form.elements.namedItem(name).value;
    const ids=[...form.querySelectorAll('[name=switch_ids]:checked')].map(x=>Number(x.value));
    const uplinks={};for(const id of ids){const raw=value('uplinks-'+id).trim();if(raw){const ports=raw.split(',').map(x=>Number(x.trim()));if(ports.some(x=>!Number.isInteger(x)||x<1))throw new Error('ifIndex uplink phải là số nguyên dương.');uplinks[id]=ports;}}
    const data={name:value('name'),cidr:value('cidr'),network_context:value('network_context'),enabled:form.elements.enabled.checked,
      reverse_dns:form.elements.reverse_dns.checked,interval_seconds:Number(value('interval_seconds')),concurrency:Number(value('concurrency')),
      timeout_seconds:Number(value('timeout_seconds')),switch_ids:ids,uplinks};
    await request('/discovery/scopes'+(scope?'/'+scope.id:''),{method:scope?'PUT':'POST',body:JSON.stringify(data)});
  },saved);
}

export function importDialog(scope,saved) {
  if(!canAdmin())return;
  openDialog('Nhập bằng chứng ARP / DHCP',`<p>Phạm vi ${e(scope.name)} · ${e(scope.cidr)}. Chỉ nhập quan sát thực tế trong 15 phút gần nhất; cache không chứng minh thiết bị đang online.</p><form id="discovery-import-form"><label>Chọn file xuất ARP / DHCP (tùy chọn)<input id="discovery-import-file" type="file" accept=".json,application/json"></label><div class="form-grid"><label>Nguồn<select name="source"><option value="host.arp">ARP từ máy trong LAN vật lý</option><option value="dhcp.lease">Lease từ DHCP server</option></select></label><label>Máy / DHCP server cung cấp dữ liệu<input name="origin" required maxlength="120"></label><label>Thời điểm quan sát<input name="observed_at" type="datetime-local" required></label></div><label>Danh sách JSON · mỗi hàng có ip, mac, hostname (tùy chọn)<textarea name="rows" rows="8" required spellcheck="false" maxlength="300000"></textarea></label><label><input name="confirmed" type="checkbox" required> Tôi xác nhận dữ liệu thuộc LAN được phép, không phải cache mạng ảo của container.</label><p role="alert" class="notice error"></p><div class="dialog-actions"><button type="submit" class="button primary">Lưu bằng chứng</button></div></form>`);
  document.getElementById('discovery-import-file').onchange=async event=>{
    const file=event.target.files?.[0],form=document.getElementById('discovery-import-form');
    if(!file)return;
    try{
      if(file.size>300000)throw new Error('File vượt quá 300 KB.');
      const data=JSON.parse(await file.text());
      if(!Array.isArray(data.rows)||!['host.arp','dhcp.lease'].includes(data.source))throw new Error('File cần có source và danh sách rows hợp lệ.');
      form.elements.source.value=data.source;form.elements.origin.value=data.origin||'';
      const date=new Date(data.observed_at);if(!Number.isFinite(date.getTime()))throw new Error('Thiếu thời điểm quan sát hợp lệ.');
      form.elements.observed_at.value=new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
      form.elements.rows.value=JSON.stringify(data.rows,null,2);
      form.elements.confirmed.checked=false;
    }catch(error){form.querySelector('[role=alert]').textContent=error.message;}
  };
  bindForm('discovery-import-form',async form=>{
    const data={source:form.elements.source.value,origin:form.elements.origin.value,
      observed_at:new Date(form.elements.observed_at.value).toISOString(),physical_lan_confirmed:form.elements.confirmed.checked,
      rows:JSON.parse(form.elements.rows.value)};
    await request(`/discovery/scopes/${scope.id}/evidence`,{method:'POST',body:JSON.stringify(data)});
  },saved);
}

export function enrollmentDialog(assets,saved) {
  if(!canAdmin()||!assets.length)return;
  openDialog('Xác nhận thêm vào Monitoring',`<p>${assets.length} thiết bị sẽ được cấp quyền đo ICMP theo IP dưới đây. IP thay đổi về sau phải được xem xét; không tự đổi đích Monitoring. Toàn bộ lô được lưu cùng nhau.</p><form id="enrollment-form">${assets.map(a=>`<div class="discovery-source"><p>Asset #${a.id} · ${e(a.latest.ip)} · ${e(a.mac||'Chưa rõ MAC')}</p><label>Tên mục tiêu<input name="asset-${a.id}" required maxlength="120" pattern="[A-Za-z0-9][A-Za-z0-9 _.\\-]*" value="asset-${a.id}"></label></div>`).join('')}<label><input name="confirmed" type="checkbox" required> Tôi xác nhận quyền giám sát các IP trong danh sách.</label><p role="alert" class="notice error"></p><div class="dialog-actions"><button type="submit" class="button primary">Xác nhận &amp; thêm ${assets.length} thiết bị</button></div></form>`);
  bindForm('enrollment-form',async form=>request('/inventory/enroll',{method:'POST',body:JSON.stringify({confirmed:form.elements.confirmed.checked,
    items:assets.map(a=>({asset_id:a.id,ip:a.latest.ip,name:form.elements.namedItem('asset-'+a.id).value}))})}),saved);
}
