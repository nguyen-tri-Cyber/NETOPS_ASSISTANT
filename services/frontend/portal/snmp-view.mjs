import {escapeHTML as e, formatTime, number, panel, table, empty} from './core.mjs';

const value = (v, unit='') => v == null ? '—' : `${number(v)}${unit}`;
const status = (v) => ({1:'Up',2:'Down',3:'Testing',4:'Unknown',5:'Dormant',6:'Not present',7:'Lower layer down'}[v] || 'Chưa đo');

export function bandwidthChart(snapshots, index) {
  const rows=[...snapshots].reverse().map(s=>({at:s.measured_at,
    row:s.ok&&s.current_configuration!==false?s.data.interfaces?.find(i=>i.if_index===index):null}));
  const values=rows.flatMap(s=>[s.row?.in_bps,s.row?.out_bps]).filter(v=>v!=null&&Number.isFinite(v));
  if (!values.length) return empty('Chưa đủ dữ liệu băng thông','Cần hai lần đo hợp lệ; reset, khoảng trống và counter không hỗ trợ được giữ là chưa biết.');
  const max=Math.max(1,...values), first=Date.parse(rows[0].at), last=Date.parse(rows.at(-1).at);
  const x=at=>50+(last===first?305:(Date.parse(at)-first)/(last-first)*610);
  const y=v=>170-v/max*140;
  const lines=['in','out'].map((dir,n)=>{
    let segments=[],current=[];
    for(const row of rows) {
      const v=row.row?.[dir+'_bps'];
      if(v==null) {if(current.length)segments.push(current);current=[];}
      else current.push(`${x(row.at)},${y(v)}`);
    }
    if(current.length)segments.push(current);
    return segments.map(s=>`<polyline class="snmp-${dir}" points="${s.join(' ')}"/>`).join('')+
      rows.filter(s=>s.row?.[dir+'_bps']!=null).map(s=>`<circle class="snmp-${dir}" cx="${x(s.at)}" cy="${y(s.row[dir+'_bps'])}" r="3"><title>${dir==='in'?'Nhận':'Gửi'} ${e(formatTime(s.at))}: ${value(s.row[dir+'_bps'],' bps')}</title></circle>`).join('');
  }).join('');
  return `<div class="chart-wrap"><svg class="chart snmp-chart" viewBox="0 0 720 210" role="img" aria-label="Băng thông nhận và gửi, bit mỗi giây"><text x="50" y="15">${value(max,' bps')}</text><line x1="50" x2="660" y1="170" y2="170"/>${lines}<text x="50" y="200">${e(formatTime(rows[0].at))}</text><text x="660" y="200" text-anchor="end">${e(formatTime(rows.at(-1).at))}</text></svg><p>● Nhận (xanh) · ● Gửi (tím) · Trục thời gian thực · Không điền mẫu thiếu</p></div>`;
}

export function snmpMarkup(device, data, {admin=false,error='',loading=false,selectedPort=null}={}) {
  if(!device) return empty('Chọn router hoặc switch','Mở Hạ tầng mạng và chọn SNMP trên thiết bị.');
  const buttons=`<button class="button" data-action="snmp-refresh" data-id="${device.id}">Đồng bộ</button>${admin?`<button class="button primary" data-action="snmp-config" data-id="${device.id}">Cấu hình SNMP</button>`:''}`;
  if(loading) return panel('SNMP · '+e(device.name),'Đang tải bằng chứng đã lưu…','<div class="panel-body" aria-busy="true">Đang tải…</div>',buttons);
  if(error) return panel('SNMP · '+e(device.name),'Không tải được dữ liệu',`<div class="panel-body notice error" role="alert">${e(error)}</div>`,buttons);
  const snapshots=data?.snapshots||[], latest=snapshots[0], good=snapshots.find(s=>s.ok&&s.current_configuration!==false);
  const ports=good?.data.interfaces||[], index=ports.some(p=>p.if_index===selectedPort)?selectedPort:ports[0]?.if_index;
  const stale=latest && Date.now()-Date.parse(latest.measured_at)>(data.interval_seconds||60)*2500;
  const notice=!data?.configured?'Chưa cấu hình SNMP.':!data.enabled?'Polling SNMP đang tạm dừng.':!latest?'Chưa có lần thu thập. Chờ worker.':latest.current_configuration===false?'Chưa có phép đo cho cấu hình/IP hiện tại. Lịch sử cấu hình cũ không được hiển thị thành trạng thái hiện tại.':!latest.ok?`Lần thu thập mới nhất thất bại: ${latest.error_code}. Thông tin bên dưới là lần thành công trước đó, có thể đã cũ.`:stale?'Dữ liệu quá chu kỳ cập nhật; kiểm tra worker.':'Dữ liệu đo đã lưu từ thiết bị.';
  const system=good?.data.system;
  const info=system?`<div class="panel-body info-grid">${[['Tên thiết bị',system.name],['Model',system.model],['Mô tả',system.description],['Uptime',system.uptime_ticks==null?null:value(system.uptime_ticks/100,' giây')],['CPU',value(good.data.cpu_percent,'%')],['RAM',good.data.memory?.map(m=>m.used!=null&&m.size!=null&&m.allocation_units!=null?`${value(m.used*m.allocation_units)} / ${value(m.size*m.allocation_units)} byte`:'Chưa đo').join('; ')],['Nhiệt độ',good.data.temperatures?.map(t=>value(t.celsius,' °C')).join('; ')],['Lần thành công gần nhất',formatTime(good.measured_at)]].map(([k,v])=>`<div class="info-cell"><small>${k}</small><strong>${e(v??'Không có dữ liệu')}</strong></div>`).join('')}</div>`:'';
  const map=`<div class="snmp-port-map" role="group" aria-label="Sơ đồ logic cổng theo ifIndex">${ports.map(p=>`<button type="button" class="snmp-port ${p.oper_status===1?'up':'down'} ${p.if_index===index?'selected':''}" data-action="snmp-port" data-id="${p.if_index}" aria-pressed="${p.if_index===index}" title="${e(p.name||p.description||p.if_index)}: ${status(p.oper_status)}">${e(p.name||p.if_index)}<small>${status(p.oper_status)}</small></button>`).join('')}</div>`;
  const rows=ports.map(p=>`<tr><td>${e(p.name||p.description||p.if_index)}<small class="muted"> #${p.if_index} ${e(p.alias||'')}</small></td><td>${status(p.admin_status)} / ${status(p.oper_status)}</td><td>${value(p.speed_bps,' bps')}</td><td>${value(p.in_bps)} / ${value(p.out_bps)}</td><td>${value(p.in_errors)} / ${value(p.out_errors)}</td><td>${value(p.in_discards)} / ${value(p.out_discards)}</td><td>${data.watched_interfaces?.includes(p.if_index)?'Có':'Không'}</td></tr>`).join('');
  const macs=good?.data.macs||[];
  return panel('SNMP · '+e(device.name),`${e(device.host)} · Chu kỳ ${data?.interval_seconds||'—'} giây · ${e(data?.room||'Chưa gán phòng')}`,`<div class="panel-body"><p class="notice ${latest&&!latest.ok||stale?'error':'info'}">${e(notice)}</p><p class="form-help">Lần thử gần nhất: ${e(formatTime(latest?.measured_at))}. Trạng thái SNMP độc lập với ICMP.</p></div>${info}`,buttons)+
    panel('Cổng mạng',`${ports.length} interface · Sơ đồ logic, không suy diễn vị trí cổng trên chassis`,ports.length?map+table(['Interface','Admin / Operational','Tốc độ','Nhận / Gửi (bps)','Lỗi vào / ra','Discard vào / ra','Cảnh báo'],rows):empty('Chưa có interface','Thiết bị chưa cung cấp IF-MIB hoặc chưa thu thập thành công.'))+
    panel('Băng thông · ifIndex '+(index??'—'),'Chênh lệch counter / thời gian đo · bit mỗi giây',bandwidthChart(snapshots,index),data?.next_before_id?`<button class="button" data-action="snmp-older" data-id="${device.id}">Tải lịch sử cũ</button>`:'')+
    panel('MAC Address',`${macs.length} địa chỉ học được trong snapshot thành công gần nhất`,macs.length?table(['MAC','ifIndex','Bridge port','VLAN','FDB ID'],macs.map(m=>`<tr><td class="mono">${e(m.mac)}</td><td>${e(m.if_index??'—')}</td><td>${e(m.bridge_port)}</td><td>${e(m.vlans?.join(', ')||'Không cung cấp')}</td><td>${e(m.fdb_id??'—')}</td></tr>`).join('')):empty('Chưa có MAC được thiết bị cung cấp','Có thể không hỗ trợ BRIDGE-MIB/Q-BRIDGE-MIB hoặc bảng hiện rỗng.'));
}
