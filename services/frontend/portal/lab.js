import {state as s,request,canAdmin} from './state.js';
import {escapeHTML as e,formatTime} from './core.mjs';
import {labMarkup,labAssetDetails} from './lab-view.mjs';
import {roomDialog,assignmentDialog,identityDialog,labForm} from './lab-dialogs.js';
import {openDialog} from './dialogs.js';

let version=0;
const blank=()=>({rooms:[],room:null,roomId:null,selected:new Set(),error:'',loading:false,includeArchived:false,roomsNext:null,suggestions:[],suggestionsNext:null,showSuggestions:false,filter:'',search:''});
let d=blank();
export function invalidateLab(){version++;d=blank();}
export const labView=()=>labMarkup(d,{admin:canAdmin()});
const valid=(ticket,username)=>ticket===version&&s.connected&&s.username===username&&s.page==='labs';

export async function loadLab(render,mode=''){
  if(!s.connected)return;
  const ticket=++version,username=s.username,roomId=d.roomId;
  d.loading=true;d.error='';render();
  try{
    const [list,room,suggestions]=await Promise.all([
      request(`/lab/rooms?limit=50&include_archived=${d.includeArchived}`+(mode==='rooms-more'&&d.roomsNext?'&after_id='+d.roomsNext:'')),
      roomId?request(`/lab/rooms/${roomId}?limit=100`+(mode==='machines-more'&&d.room?.next_after_id?'&after_id='+d.room.next_after_id:'')):Promise.resolve(null),
      d.showSuggestions?request('/lab/suggestions?limit=100'+(mode==='suggestions-more'&&d.suggestionsNext?'&after_id='+d.suggestionsNext:'')):Promise.resolve(null),
    ]);
    if(!valid(ticket,username))return;
    d.rooms=mode==='rooms-more'?[...d.rooms,...list.rooms]:list.rooms;d.roomsNext=list.next_after_id;
    if(room&&mode==='machines-more')room.assets=[...d.room.assets,...room.assets];
    d.room=room;
    const ids=new Set(room?.assets.map(a=>a.id)||[]);d.selected=new Set([...d.selected].filter(id=>ids.has(id)));
    if(suggestions){d.suggestions=mode==='suggestions-more'?[...d.suggestions,...suggestions.suggestions]:suggestions.suggestions;d.suggestionsNext=suggestions.next_after_id;}
  }catch(error){if(valid(ticket,username))d.error=error.message;}
  finally{if(valid(ticket,username)){d.loading=false;render();}}
}

async function allRooms(){
  const rooms=[];let after=0;
  do{const page=await request('/lab/rooms?summary=false&limit=100&after_id='+after);rooms.push(...page.rooms);after=page.next_after_id;}while(after);
  return rooms;
}

export async function assignInventoryAssets(assets,saved,preferred=null){
  if(!canAdmin()||!assets.length)return;
  const username=s.username,rooms=await allRooms();
  if(!s.connected||s.username!==username||!canAdmin())return;
  if(!rooms.length){openDialog('Chưa có phòng máy','<p>Tạo phòng tại <a href="#labs">Giám sát phòng máy</a> trước khi gán thiết bị.</p>');return;}
  assignmentDialog(assets,rooms,saved,preferred);
}

async function picker(saved){
  const username=s.username,roomId=d.roomId;
  let assets=[],next=null,selected=new Set();
  openDialog('Chọn thiết bị từ kiểm kê',`<label>Tìm IP, MAC hoặc tên máy<input id="lab-picker-search" type="search" maxlength="64"></label><button class="button" type="button" id="lab-picker-find">Tìm</button><p id="lab-picker-error" class="notice error" role="alert"></p><div id="lab-picker-list" class="lab-picker-list"></div><div class="dialog-actions"><button type="button" class="button" id="lab-picker-more" hidden>Tải thêm</button><button type="button" class="button primary" id="lab-picker-next">Tiếp tục gán phòng</button></div>`);
  let query='',generation=0;
  const load=async older=>{
    const ticket=++generation;
    try{
      const data=await request('/inventory?limit=100'+(older&&next?'&before_id='+next:'')+(query?'&search='+encodeURIComponent(query):''));
      if(ticket!==generation||!s.connected||s.username!==username||!document.getElementById('lab-picker-list'))return;
      assets=older?[...assets,...data.assets]:data.assets;next=data.next_before_id;
      document.getElementById('lab-picker-list').innerHTML=assets.length?assets.map(a=>`<label class="lab-picker-row"><input type="checkbox" value="${a.id}" ${selected.has(a.id)?'checked':''}> <span>#${a.id} · ${e(a.latest.hostname||a.latest.ip||'Chưa rõ IP')}<br><small>${e(a.mac||'Chưa rõ MAC')}${a.monitoring_device_id?' · Đã đăng ký giám sát':' · Chưa giám sát'}</small></span></label>`).join(''):'<p>Không có thiết bị phù hợp trong kiểm kê.</p>';
      document.getElementById('lab-picker-more').hidden=!next;
    }catch(error){const alert=document.getElementById('lab-picker-error');if(alert)alert.textContent=error.message;}
  };
  document.getElementById('lab-picker-list').onchange=event=>{const id=Number(event.target.value);if(event.target.checked){if(selected.size>=100){event.target.checked=false;document.getElementById('lab-picker-error').textContent='Chọn tối đa 100 thiết bị mỗi lô.';return;}selected.add(id);}else selected.delete(id);};
  document.getElementById('lab-picker-find').onclick=()=>{query=document.getElementById('lab-picker-search').value.trim();selected.clear();return load(false);};
  document.getElementById('lab-picker-more').onclick=()=>load(true);
  document.getElementById('lab-picker-next').onclick=async()=>{
    const chosen=assets.filter(a=>selected.has(a.id));
    if(!chosen.length){document.getElementById('lab-picker-error').textContent='Chọn ít nhất một thiết bị.';return;}
    try{await assignInventoryAssets(chosen,saved,roomId);}catch(error){const alert=document.getElementById('lab-picker-error');if(alert)alert.textContent=error.message;}
  };
  await load(false);
}

export async function labAction(name,id,render){
  const saved=()=>{d.selected.clear();return loadLab(render);};
  if(name==='lab-create')return roomDialog(null,saved);
  if(name==='lab-edit')return roomDialog(d.room,saved);
  if(name==='lab-open'){d.roomId=Number(id);d.room=null;d.selected.clear();d.filter='';d.search='';return loadLab(render);}
  if (name === 'lab-close') {
    d.roomId = null;
    d.room = null;
    d.selected.clear();
    return loadLab(render);
  }
  if(name==='lab-archived'){d.includeArchived=!d.includeArchived;return loadLab(render);}
  if(name==='lab-select'){const n=Number(id);if(d.selected.has(n))d.selected.delete(n);else if(d.selected.size<100)d.selected.add(n);render();return;}
  if(name==='lab-select-all'){d.selected=new Set((d.room?.assets||[]).filter(a=>(!d.filter||a.state===d.filter)&&(!d.search||[a.ip,a.mac,a.hostname,a.monitoring_name].some(v=>String(v||'').toLocaleLowerCase('vi').includes(d.search.toLocaleLowerCase('vi'))))).slice(0,100).map(a=>a.id));render();return;}
  if(name==='lab-search'){d.filter=document.getElementById('lab-filter').value;d.search=document.getElementById('lab-search').value.trim();render();return;}
  if(name==='lab-clear'){d.filter='';d.search='';render();return;}
  if(name==='lab-detail'){const asset=d.room?.assets.find(a=>a.id===Number(id));if(asset)openDialog(asset.hostname||'Thiết bị #'+asset.id,labAssetDetails(asset));return;}
  if(name==='lab-identity'){const asset=d.room?.assets.find(a=>a.id===Number(id));if(asset)identityDialog(asset,saved);return;}
  if(name==='lab-assign'&&canAdmin())return picker(saved);
  if(name==='lab-unassign'&&canAdmin()&&d.selected.size){
    const roomId=d.roomId,ids=[...d.selected];
    openDialog('Bỏ gán thiết bị khỏi phòng',`<form id="lab-unassign-form"><p>Bỏ gán ${ids.length} thiết bị khỏi phòng ${e(d.room.name)}. Dữ liệu kiểm kê và giám sát vẫn được lưu.</p><label><input name="confirmed" type="checkbox" required> Tôi xác nhận danh sách đã chọn.</label><p class="notice error" role="alert"></p><div class="dialog-actions"><button class="button primary" type="submit">Xác nhận bỏ gán</button></div></form>`);
    return labForm('lab-unassign-form',form=>request(`/lab/rooms/${roomId}/unassignments`,{method:'POST',body:JSON.stringify({confirmed:form.elements.confirmed.checked,asset_ids:ids})}),saved);
  }
  if(name==='lab-suggestions'){d.showSuggestions=!d.showSuggestions;return loadLab(render);}
  if(name==='lab-approve'&&canAdmin()){
    const item=d.suggestions.find(i=>i.asset_id===Number(id));if(!item||item.ambiguous)return;
    openDialog('Xác nhận đề xuất phân phòng',`<form id="lab-suggestion-form"><p>Thiết bị #${item.asset_id} · ${e(item.mac)} · ${e(item.ip||'Chưa rõ IP')}</p><p>Switch #${e(item.candidate.switch_id)} · cổng ${e(item.candidate.if_index)} · ${e(formatTime(item.observed_at))}</p><p>Phòng đề xuất: <strong>${e(item.room_names[0])}</strong></p>${item.current_room_id?'<label><input name="replace_existing" type="checkbox" required> Cho phép chuyển thiết bị khỏi phòng hiện tại.</label>':''}<label><input name="confirmed" type="checkbox" required> Tôi đã xem bằng chứng và xác nhận phòng máy.</label><p class="notice error" role="alert"></p><div class="dialog-actions"><button class="button primary" type="submit">Xác nhận phân phòng</button></div></form>`);
    return labForm('lab-suggestion-form',form=>request(`/lab/rooms/${item.room_ids[0]}/suggestions/confirm`,{method:'POST',body:JSON.stringify({confirmed:form.elements.confirmed.checked,replace_existing:!!form.elements.replace_existing?.checked,items:[{asset_id:item.asset_id,digest:item.digest}]})}),saved);
  }
  return loadLab(render,name==='lab-machines-more'?'machines-more':name==='lab-rooms-more'?'rooms-more':name==='lab-suggestions-more'?'suggestions-more':'');
}

document.addEventListener('change',event=>{if(event.target.id==='lab-filter')document.querySelector('[data-action="lab-search"]')?.click();});
document.addEventListener('keydown',event=>{if(event.target.id==='lab-search'&&event.key==='Enter'){event.preventDefault();document.querySelector('[data-action="lab-search"]')?.click();}});
