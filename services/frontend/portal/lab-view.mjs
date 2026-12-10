import {escapeHTML as e,formatTime,panel,empty,table} from './core.mjs';

export const labLabels={responsive:'Có phản hồi',no_response:'Không phản hồi',unknown:'Chưa xác định',stale:'Dữ liệu cũ',unmonitored:'Chưa giám sát',identity_review:'Cần xác nhận định danh'};
export const labNotice='Không phản hồi ICMP chưa đủ kết luận máy đã tắt hoặc mất Internet. MAC–Switch–Port là bằng chứng quan sát, chưa xác minh kết nối vật lý trực tiếp.';
const button = (action, id, label, {primary = false, attributes = ''} = {}) =>
  `<button type="button" class="button small${primary ? ' primary' : ''}" data-action="${action}" data-id="${e(id)}" ${attributes}>${label}</button>`;
const status=(state,label=labLabels[state]||labLabels.unknown)=>`<span class="lab-status lab-${e(state||'unknown')}">${e(label)}</span>`;
const assetStatus = asset => status(asset.state, asset.binding_ended_at ? 'Liên kết IP–MAC đã kết thúc' : undefined);
const screen='<svg class="lab-monitor" viewBox="0 0 48 40" aria-hidden="true"><rect x="4" y="3" width="40" height="26" rx="2"/><path d="M18 36h12m-6-7v7M9 23h30"/></svg>';
const ports=a=>(a.location?.candidates||[]).map(c=>`Switch #${c.switch_id} · cổng ${c.if_index}`).join('; ')||'Chưa xác định switch/cổng';
const rate=value=>Number.isFinite(value)?`${(value/1e6).toLocaleString('vi-VN',{maximumFractionDigits:2})} Mb/s`:'Chưa có dữ liệu';

export function labAssetDetails(asset){
  return `<div class="lab-detail">${assetStatus(asset)}<dl>${[
    ['IP quan sát',asset.ip],['IP đã đăng ký',asset.monitoring_host],['MAC',asset.mac],['Tên máy',asset.hostname],
    ['Switch / cổng',ports(asset)],['Thời điểm đo',formatTime(asset.measured_at)],['Lần quan sát gần nhất',formatTime(asset.last_seen_at)],
    ['Phép đo khám phá mạng',asset.discovery_response===true?'Có phản hồi':asset.discovery_response===false?'Không phản hồi':'Chưa xác định'],
    ['Thời điểm khám phá mạng',formatTime(asset.last_probe_at)],['Mã lỗi đo',asset.error_code||'Không có'],
  ].map(([label,value])=>`<dt>${label}</dt><dd>${e(value||'Chưa xác định')}</dd>`).join('')}</dl><p class="measurement-help">${labNotice}</p></div>`;
}

function switchPanel(room){
  const sw=room.switch;
  if(!sw)return panel('Switch phụ trách','',`<p class="panel-body">Chưa chọn switch phụ trách phòng.</p>`);
  const rows=(sw.uplinks||[]).map(p=>`<tr><td>${e(p.name||'Cổng '+p.if_index)} · #${p.if_index}</td><td>${e(({1:'Liên kết hoạt động',2:'Liên kết không hoạt động',7:'Lớp dưới không hoạt động'})[p.oper_status]||'Chưa xác định')}</td><td>${rate(p.in_bps)}</td><td>${rate(p.out_bps)}</td></tr>`).join('');
  return panel(e(sw.name),`${e(sw.host)} · SNMP · ${e(formatTime(sw.measured_at))}`,`<div class="panel-body">${status(sw.state)}${sw.error_code?`<p>${e(sw.error_code)}</p>`:''}</div>${rows?table(['Uplink','Trạng thái cổng','Băng thông vào','Băng thông ra'],rows):'<p class="panel-body">Chưa có dữ liệu uplink phù hợp. Chọn ifIndex uplink trong cấu hình phòng và bật SNMP cho switch.</p>'}${sw.stale?'<p class="measurement-help">Dữ liệu switch đã cũ; số liệu cũ chỉ dùng tham khảo.</p>':''}`);
}

function suggestionsPanel(d,admin){
  if(!d.showSuggestions)return '';
  const rows=(d.suggestions||[]).map(item=>`<tr><td>#${item.asset_id}<br>${e(item.hostname||item.ip||'Chưa rõ IP')}<br><small>${e(item.mac)}</small></td><td>Switch #${e(item.candidate?.switch_id)} · cổng ${e(item.candidate?.if_index)}<br><small>${e(formatTime(item.observed_at))}</small></td><td>${e((item.room_names||[]).join(' / '))}${item.ambiguous?'<br><strong>Nhiều phòng phù hợp · cần gán thủ công</strong>':''}${item.current_room_id?'<br><small>Thiết bị đang thuộc một phòng khác</small>':''}</td><td>${admin&&!item.ambiguous?button('lab-approve',item.asset_id,'Xem và xác nhận'):''}</td></tr>`).join('');
  return panel('Đề xuất phân phòng','Chỉ gán sau khi quản trị viên xem bằng chứng và xác nhận.',rows?table(['Thiết bị','Bằng chứng MAC–Switch–Port','Phòng phù hợp','Thao tác'],rows):empty('Chưa có đề xuất phù hợp','Cần bằng chứng mới, cổng duy nhất và switch được gắn với phòng. Cổng chung và uplink không được dùng để đề xuất.'),'',d.suggestionsNext?button('lab-suggestions-more','','Xem thêm đề xuất'):'');
}

export function labMarkup(d,{admin=false}={}){
  const rooms=d.rooms||[],room=d.room,selected=d.selected||new Set();
  const showSuggestions = Boolean(d.showSuggestions);
  const suggestionsButton = button('lab-suggestions', '', 'Đề xuất phân phòng', {
    attributes: `id="lab-suggestions-toggle" aria-expanded="${showSuggestions}" aria-controls="lab-suggestions-panel"`,
  });
  const suggestions = `<div id="lab-suggestions-panel"${showSuggestions ? '' : ' hidden'}>${suggestionsPanel(d, admin)}</div>`;
  const notice = `
    ${rooms.length || room ? `<p class="measurement-help">${labNotice}</p>` : ''}
    ${d.error ? `<p class="notice error" role="alert">${e(d.error)}</p>` : ''}
    ${d.loading ? '<p role="status" aria-live="polite">Đang tải phòng máy…</p>' : ''}`;
  if (!room) {
    const controls = `<div class="row-actions lab-toolbar" role="group" aria-label="Danh sách phòng máy">
      ${admin ? button('lab-create', '', '+ Thêm phòng máy', {primary: true}) : ''}
      <a class="button small" href="#inventory">Kiểm kê thiết bị →</a>
      ${suggestionsButton}
      ${button('lab-archived', '', d.includeArchived ? 'Ẩn phòng đã lưu trữ' : 'Hiện phòng đã lưu trữ', {attributes: 'id="lab-archived-toggle"'})}
    </div>`;
    const cards = rooms.map(r => {
      const counts = Object.entries(labLabels).filter(([key]) => r.counts?.[key])
        .map(([key, label]) => `<span class="lab-${key}">${r.counts[key]} ${label.toLocaleLowerCase('vi')}</span>`)
        .join('');
      return `<button type="button" class="lab-room-card" data-action="lab-open" data-id="${r.id}">
        <span class="lab-room-name">${e(r.name)}${r.archived ? ' · Đã lưu trữ' : ''}</span>
        <span class="muted">${e(r.location || 'Chưa khai báo vị trí')}</span>
        <strong>${r.counts?.assigned || 0} / ${r.expected_count} máy</strong>
        <span class="lab-room-counts">${counts || 'Chưa có thiết bị'}</span>
        <span class="muted">${r.switch ? e(r.switch.name) + ' · ' + e(labLabels[r.switch.state] || labLabels.unknown) : 'Chưa chọn switch'}</span>
      </button>`;
    }).join('');
    const overview = cards
      ? `<div class="lab-rooms">${cards}</div>${d.roomsNext ? button('lab-rooms-more', '', 'Tải thêm phòng') : ''}`
      : empty('Chưa có phòng máy', admin ? 'Tạo phòng rồi gán thiết bị từ Kiểm kê thiết bị.' : 'Danh sách sẽ hiển thị khi quản trị viên tạo phòng.');
    return controls + notice + suggestions + overview;
  }
  const assets=room.assets||[];
  const visible=assets.filter(a=>(!d.filter||a.state===d.filter)&&(!d.search||[a.ip,a.mac,a.hostname,a.monitoring_name].some(v=>String(v||'').toLocaleLowerCase('vi').includes(d.search.toLocaleLowerCase('vi')))));
  const grid=visible.map(a=>`<article class="lab-computer lab-${e(a.state)}">${admin?`<label class="lab-select"><input type="checkbox" data-action="lab-select" data-id="${a.id}" ${selected.has(a.id)?'checked':''}> Chọn #${a.id}</label>`:''}<button type="button" class="lab-computer-main" data-action="lab-detail" data-id="${a.id}">${screen}<strong>${e(a.hostname||a.monitoring_name||'Thiết bị #'+a.id)}</strong>${assetStatus(a)}<span class="mono">${e(a.ip||'Chưa rõ IP')}</span><small class="mono">${e(a.mac||'Chưa rõ MAC')}</small><small>${e(ports(a))}</small><small>Đo: ${e(formatTime(a.measured_at))}</small></button>${admin&&a.state==='identity_review'&&!a.binding_ended_at?button('lab-identity',a.id,'Xác nhận lại định danh'):''}</article>`).join('');
  const stats=`<div class="lab-legend">${Object.entries(labLabels).map(([key,label])=>`<span class="lab-status lab-${key}">${label}: ${room.counts?.[key]||0}</span>`).join('')}</div>`;
  const actions = `<div class="row-actions lab-toolbar" role="group" aria-label="Thao tác trong phòng">
    ${button('lab-close', '', '← Tất cả phòng')}
    ${admin && !room.archived ? button('lab-assign', room.id, 'Gán từ kiểm kê', {primary: true}) : ''}
    ${admin ? button('lab-edit', room.id, 'Sửa phòng') : ''}
    ${suggestionsButton}
    ${admin && selected.size ? button('lab-unassign', room.id, `Bỏ gán ${selected.size} thiết bị`) : ''}
  </div>`;
  const filters=`<div class="discovery-filters"><label>Trạng thái<select id="lab-filter"><option value="">Tất cả</option>${Object.entries(labLabels).map(([key,label])=>`<option value="${key}" ${d.filter===key?'selected':''}>${label}</option>`).join('')}</select></label><label>Tìm IP, MAC hoặc tên máy<input type="search" id="lab-search" value="${e(d.search||'')}" maxlength="120"></label>${button('lab-search','','Lọc')}${button('lab-clear','','Xóa bộ lọc')}${admin?button('lab-select-all','','Chọn trang hiện tại'):''}</div>`;
  const body=`<p class="lab-room-location">${e(room.location||'Chưa khai báo vị trí')} · Đã gán ${room.counts?.assigned||0} / ${room.expected_count} máy dự kiến${room.archived?' · Phòng đã lưu trữ':''}</p>${stats}${filters}<p class="muted">Đang hiển thị ${visible.length} / ${assets.length} máy đã tải. Bộ lọc áp dụng trên các máy đã tải.</p>${grid?`<div class="lab-computers">${grid}</div>`:empty('Chưa có máy phù hợp','Gán máy từ kiểm kê hoặc thay đổi bộ lọc.')}${room.next_after_id?button('lab-machines-more','','Tải thêm máy'):''}`;
  return actions + notice + suggestions + panel(e(room.name), '', body) + switchPanel(room);
}
