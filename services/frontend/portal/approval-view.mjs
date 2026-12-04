import {escapeHTML as e, panel, empty, formatTime} from './core.mjs';
import {categories, targetKinds} from './targets.mjs';

const statuses={pending:'Chờ phê duyệt',executing:'Đang thực hiện',succeeded:'Đã thực hiện',
  failed:'Thất bại',rejected:'Đã từ chối',expired:'Hết hạn',stale:'Cần đề xuất mới'};
const actions={
  'device.create':['Thêm mục tiêu','Thêm mục tiêu này vào danh sách giám sát.'],
  'device.update':['Sửa cấu hình','Áp dụng cấu hình mới cho mục tiêu đang giám sát.'],
  'device.delete':['Xóa mục tiêu','Xóa mục tiêu và toàn bộ lịch sử liên quan. Không thể hoàn tác.'],
  'device.check':['Kiểm tra ngay','Chạy một phép đo mới và lưu kết quả vào lịch sử.'],
  'device.diagnostic':['Chẩn đoán mạng','Chạy chẩn đoán mới theo giao thức được chọn.'],
  'incident.acknowledge':['Tiếp nhận sự cố','Ghi nhận bạn là người tiếp nhận sự cố này.'],
  'notification.retry':['Gửi lại thông báo','Thử gửi lại thông báo thất bại tới người nhận đã cấu hình.'],
  'telegram.update':['Cấu hình Telegram','Cập nhật trạng thái cảnh báo và danh sách người nhận.'],
  'user.create':['Tạo tài khoản','Tạo người dùng mới với vai trò được chỉ định.'],
};
const fields={name:'Tên mục tiêu',host:'Địa chỉ',service_type:'Giao thức',target_scope:'Phạm vi',
  target_category:'Phân hệ',target_kind:'Loại mục tiêu',port:'Cổng',path:'Đường dẫn',
  interval_seconds:'Chu kỳ kiểm tra',timeout_seconds:'Thời gian chờ',enabled:'Giám sát / thông báo',
  authorized:'Cho phép kiểm tra',username:'Tên đăng nhập',role:'Vai trò',chat_ids:'Người nhận Telegram',
  protocol:'Giao thức chẩn đoán',device_id:'Mã mục tiêu',incident_id:'Mã sự cố',
  summary:'Nội dung sự cố',severity:'Mức độ',acknowledged_by:'Người tiếp nhận',
  acknowledged_at:'Thời gian tiếp nhận',recovered_at:'Thời gian phục hồi',status:'Trạng thái',
  attempts:'Số lần gửi',next_attempt_at:'Lần thử tiếp theo',deliveries:'Kết quả gửi'};

export const approvalStatus=row=>row.status==='pending'&&!(Date.parse(row.expires_at)>Date.now())?'expired':row.status;
export function approvalTarget(row){
  return row.parameters?.name||row.snapshot?.name||row.parameters?.username||
    (row.target_id!=null?`${row.action?.startsWith('incident.')?'Sự cố':row.action?.startsWith('notification.')?'Thông báo':'Mục tiêu'} #${row.target_id}`:
      row.action==='telegram.update'?'Thông báo Telegram':row.label||'Đề xuất quản trị');
}
function value(key,data){
  if(data==null)return 'Chưa thiết lập';
  if(typeof data==='boolean')return data?'Bật':'Tắt';
  if(key.endsWith('_seconds'))return `${data} giây`;
  if(key.endsWith('_at'))return formatTime(data);
  if(key==='target_category')return categories[data]||data;
  if(key==='target_kind')return targetKinds[data]?.[1]||data;
  if(key==='target_scope')return {network:'Mạng nội bộ',public_web:'Website công khai'}[data]||data;
  if(key==='role')return {admin:'Quản trị viên',operator:'Vận hành',viewer:'Chỉ xem'}[data]||data;
  if(['service_type','protocol'].includes(key))return String(data).toUpperCase();
  if(Array.isArray(data))return data.length?data.map(item=>typeof item==='object'?JSON.stringify(item):item).join(', '):'Không có';
  return typeof data==='object'?JSON.stringify(data):String(data);
}
function technical(row){
  return `<details class="approval-technical"><summary>Dữ liệu kỹ thuật</summary><p>Mã đề xuất: <code>${e(row.id||'—')}</code> · <code>${e(row.action||'—')}</code></p>
    <h4>Cấu hình trước</h4><pre class="approval-json">${e(JSON.stringify(row.snapshot||{},null,2))}</pre>
    <h4>Tham số đề xuất</h4><pre class="approval-json">${e(JSON.stringify(row.parameters||{},null,2))}</pre></details>`;
}
export function approvalReview(row){
  const before=row.snapshot||{},after=row.parameters||{};
  const compare=['device.update','telegram.update'].includes(row.action);
  const keys=Object.keys(after).filter(key=>!compare||JSON.stringify(before[key])!==JSON.stringify(after[key]));
  const table=keys.length?`<div class="approval-table-wrap" tabindex="0" role="region" aria-label="Chi tiết thay đổi"><table class="approval-table">
    <thead><tr><th scope="col">Thông tin</th>${compare?'<th scope="col">Trước thay đổi</th>':''}<th scope="col">${compare?'Sau thay đổi':'Cấu hình đề xuất'}</th></tr></thead>
    <tbody>${keys.map(key=>`<tr><th scope="row">${e(fields[key]||key)}</th>${compare?`<td class="approval-before">${e(value(key,before[key]))}</td>`:''}<td class="approval-after">${e(value(key,after[key]))}</td></tr>`).join('')}</tbody></table></div>`:
    `<p class="approval-effect">${e(compare?'Cấu hình đề xuất giống cấu hình hiện tại.':actions[row.action]?.[1]||row.label||'Xem dữ liệu kỹ thuật để kiểm tra nội dung.')}</p>`;
  const context=!compare&&Object.keys(before).length&&!row.action?.endsWith('.create')?
    `<dl class="approval-context">${Object.entries(before).map(([key,v])=>`<div><dt>${e(fields[key]||key)}</dt><dd>${e(value(key,v))}</dd></div>`).join('')}</dl>`:'';
  return `${row.action==='device.delete'?'<p class="approval-warning" role="note">Xóa vĩnh viễn mục tiêu cùng kết quả đo và lịch sử liên quan. Hãy kiểm tra đúng mục tiêu trước khi duyệt.</p>':''}
    ${table}${context}${technical(row)}`;
}
function proposalCard(row){
  const status=approvalStatus(row),pending=status==='pending',target=approvalTarget(row);
  return `<article class="approval-card ${pending?'is-pending':''}">
    <div class="approval-card-heading"><div><p class="approval-action">${e(actions[row.action]?.[0]||row.label||'Thao tác quản trị')}</p><h3>${e(target)}</h3>
      ${row.parameters?.host||row.snapshot?.host?`<p class="approval-host">${e(row.parameters?.host||row.snapshot?.host)}</p>`:''}</div>
      <span class="approval-status ${e(status||'unknown')}">${e(statuses[status]||status||'Chưa rõ')}</span></div>
    <p class="approval-reason"><span>Lý do đề xuất</span>${e(row.reason||'Chưa có lý do được ghi nhận.')}</p>
    <div class="approval-meta"><span>Tạo lúc <time>${e(formatTime(row.created_at))}</time></span><span>${pending?'Cần duyệt trước':'Hạn duyệt'} <time>${e(formatTime(row.expires_at))}</time></span></div>
    <details class="approval-review"><summary>Xem nội dung ${row.action==='device.update'||row.action==='telegram.update'?'thay đổi':'đề xuất'}</summary><div class="approval-review-body">${approvalReview(row)}</div></details>
    ${row.error?`<p class="approval-warning" role="alert">${e(row.error)}</p>`:''}
    ${status==='executing'?'<p class="approval-effect">Đang xử lý. Nếu bị gián đoạn, đối chiếu kết quả trước khi tạo đề xuất khác.</p>':''}
    ${status==='stale'?'<p class="approval-effect">Dữ liệu mục tiêu đã thay đổi. Yêu cầu AI đọc lại và lập đề xuất mới.</p>':''}
    ${row.result?`<details class="approval-technical"><summary>Kết quả thực hiện</summary><pre class="approval-json">${e(JSON.stringify(row.result,null,2))}</pre></details>`:''}
    ${row.decided_by?`<p class="approval-decision">${e(row.decided_by)} đã quyết định · ${e(formatTime(row.decided_at))}</p>`:''}
    ${pending?`<div class="approval-card-footer"><span>Chỉ thực hiện sau khi bạn xác nhận.</span><div class="approval-buttons"><button class="button" data-action="agent-reject" data-id="${e(row.id)}" aria-label="Từ chối: ${e(target)}">Từ chối</button><button class="button ${row.action==='device.delete'?'danger':'primary'}" data-action="agent-approve" data-id="${e(row.id)}" aria-label="Xem và phê duyệt: ${e(target)}">Xem &amp; phê duyệt</button></div></div>`:''}
  </article>`;
}
export function approvalsPanel(rows=[],error='',next=null){
  const pending=rows.filter(row=>approvalStatus(row)==='pending');
  const completed=rows.filter(row=>approvalStatus(row)==='succeeded');
  const ordered=[...pending,...rows.filter(row=>approvalStatus(row)!=='pending')];
  const body=`<div class="approval-workspace"><div class="approval-overview"><div><span class="approval-kicker">BẠN KIỂM SOÁT THAY ĐỔI</span><p>AI đề xuất. Bạn xem xét và quyết định.</p></div>
    <div class="approval-counts" aria-label="Thống kê các đề xuất đã tải"><span><b>${pending.length}</b> chờ duyệt</span><span><b>${completed.length}</b> đã thực hiện</span></div></div>
    ${error?`<div class="notice error" role="alert">${e(error)}</div>`:''}
    ${!rows.length&&!error?empty('Chưa có đề xuất AI','Yêu cầu NetOps lập đề xuất trong ChatGPT. Đề xuất sẽ xuất hiện ở đây để bạn xem và phê duyệt.'):
      `<div class="approval-list">${ordered.map(proposalCard).join('')}</div>`}
    ${next?'<div class="approval-pagination"><button class="button" data-action="older-approvals">Tải đề xuất cũ hơn</button><span class="muted">Thống kê chỉ tính các đề xuất đã tải.</span></div>':''}
    <ol class="approval-steps" aria-label="Quy trình phê duyệt"><li><b>1</b> Xem nội dung</li><li><b>2</b> Xác thực bằng mật khẩu</li><li><b>3</b> Thực hiện &amp; ghi nhật ký</li></ol></div>`;
  return panel('Phê duyệt AI','Xem xét các thao tác quản trị được đề xuất từ ChatGPT.',body,
    '<button class="button" data-action="refresh-approvals">Làm mới danh sách</button>');
}
