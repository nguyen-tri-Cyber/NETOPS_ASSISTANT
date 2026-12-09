import { escapeHTML as e, incidentOpen, networkSummary, number } from './core.mjs';

export const categories = { infrastructure: 'Hạ tầng mạng', services: 'Dịch vụ & Website' };
export const targetKinds = {
  router: ['infrastructure', 'Router', 'icmp', null],
  switch: ['infrastructure', 'Switch', 'icmp', null],
  firewall: ['infrastructure', 'Firewall', 'icmp', null],
  server: ['infrastructure', 'Máy chủ', 'icmp', null],
  vm: ['infrastructure', 'Máy ảo', 'icmp', null],
  network_device: ['infrastructure', 'Hạ tầng khác', 'icmp', null],
  website: ['services', 'Website', 'https', 443],
  api: ['services', 'API', 'https', 443],
  database: ['services', 'Database', 'tcp', null],
  dns: ['services', 'DNS', 'dns', 53],
  ssh: ['services', 'SSH', 'tcp', 22],
  tls: ['services', 'TLS', 'tls', 443],
  other_service: ['services', 'Dịch vụ khác', 'tcp', null],
};
export const kindOf = d => d.target_kind || ({ icmp: 'network_device', http: 'website', https: 'website', dns: 'dns', tls: 'tls' }[d.service_type] || 'other_service');
export const categoryOf = d => d.target_category || targetKinds[kindOf(d)]?.[0] || 'services';
export const kindLabel = d => targetKinds[kindOf(d)]?.[1] || 'Chưa phân loại';
export const scopedDevices = (devices, category = '') => devices.filter(d => !category || categoryOf(d) === category);
export const classification = d => `${categories[categoryOf(d)]} · ${kindLabel(d)}`;
export const categorySelect = (value = '', id = 'target-category') => `<label>Phân hệ<select id="${id}"><option value="">Tất cả mục tiêu</option>${Object.entries(categories).map(([key, label]) => `<option value="${key}" ${value === key ? 'selected' : ''}>${e(label)}</option>`).join('')}</select></label>`;
export const measurementHelp = d => {
  const kind = kindOf(d);
  if (d.service_type === 'tcp') return `${kindLabel(d)}: chỉ kiểm tra kết nối cổng TCP; chưa kiểm tra ${kind === 'database' ? 'truy vấn hoặc đăng nhập database' : kind === 'ssh' ? 'bắt tay hoặc đăng nhập SSH' : 'chức năng ứng dụng'}.`;
  if (['http', 'https'].includes(d.service_type)) return `Thời gian TCP${d.service_type === 'https' ? ', TLS' : ''} và chờ dòng trạng thái HTTP, kể cả GET dự phòng. Mỗi lượt mở kết nối mới. Không gồm DNS hoặc tải toàn trang; không phải RTT ping.`;
  if (d.service_type === 'icmp') return 'RTT chỉ tính gói có phản hồi, không gồm DNS hoặc khởi chạy lệnh. Phản hồi <1 ms dùng cận trên 1 ms. Không phản hồi ICMP không chứng minh mất gói TCP/HTTPS hoặc thiết bị ngừng hoạt động.';
  if (d.service_type === 'tls') return 'Kiểm tra bắt tay TLS và chứng chỉ tại cổng đã khai báo.';
  return d.port ? 'Kiểm tra truy vấn DNS tại máy chủ và tên cần phân giải đã cấu hình.'
    : 'Kiểm tra phân giải hostname tại nguồn giám sát; chưa truy vấn trực tiếp máy chủ DNS đã chỉ định.';
};

export function icmpSampleText(result) {
  if (result.sample_complete === false) return 'Mẫu ping chưa hoàn tất; chưa tính tỷ lệ không phản hồi ICMP.';
  const sent = result.packets_sent, replies = result.echo_replies;
  if (!Number.isInteger(sent) || !Number.isInteger(replies) || sent <= 0 || replies < 0 || replies > sent)
    return 'Chưa có thống kê số gói ICMP cho mẫu này.';
  return `ICMP: nhận ${replies}/${sent} gói; không phản hồi ${number(100 * (sent - replies) / sent)}% trong mẫu này. Không suy ra mất gói TCP/HTTPS.`;
}

export function icmpStatsFor(check, metrics) {
  const result = {};
  const fields = {icmp_packets_sent:'packets_sent', icmp_echo_replies:'echo_replies', icmp_sample_complete:'sample_complete'};
  for (const metric of metrics) {
    if (String(metric.device_id) !== String(check.device_id) || Date.parse(metric.measured_at) !== Date.parse(check.checked_at)) continue;
    const field = fields[metric.name];
    if (field) result[field] = field === 'sample_complete' ? Boolean(metric.value) : metric.value;
  }
  return result;
}
export function categoryCards(devices, incidents) {
  return `<div class="target-categories">${Object.entries(categories).map(([category, label]) => {
    const rows = scopedDevices(devices, category), counts = networkSummary(rows);
    const ids = new Set(rows.map(d => d.id));
    const open = incidents.filter(i => ids.has(i.device_id) && incidentOpen(i)).length;
    return `<a href="#${category}" class="target-category-card"><div class="target-category-heading"><span class="category-mark ${category}" aria-hidden="true">${category === 'infrastructure' ? '▤' : '◎'}</span><div><h2>${e(label)}</h2><p>${category === 'infrastructure' ? 'Router, Switch, Firewall, máy chủ, máy ảo' : 'Website, API, Database, DNS, SSH, TLS'}</p></div><span class="category-total num">${counts.total}</span></div><div class="category-health"><span><b class="num">${counts.online}</b> phép đo đạt</span><span class="${counts.offline ? 'red' : ''}"><b class="num">${counts.offline}</b> không đạt</span><span><b class="num">${open}</b> sự cố mở</span></div><div class="category-foot"><span>${counts.unknown} chưa đo · ${counts.disabled} tạm dừng · ${counts.unauthorized} chưa cấp phép</span><strong>Quản lý →</strong></div></a>`;
  }).join('')}</div>`;
}
