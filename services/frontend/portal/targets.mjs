import { escapeHTML as e, networkSummary } from './core.mjs';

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
  if (['http', 'https'].includes(d.service_type)) return 'Kiểm tra phản hồi HTTP và độ trễ; HTTPS có kiểm tra TLS. Không đánh giá toàn bộ chức năng website/API.';
  if (d.service_type === 'icmp') return 'Kiểm tra phản hồi ICMP từ nguồn giám sát; không phản hồi chưa đủ kết luận toàn bộ thiết bị ngừng hoạt động.';
  if (d.service_type === 'tls') return 'Kiểm tra bắt tay TLS và chứng chỉ tại cổng đã khai báo.';
  return d.port ? 'Kiểm tra truy vấn DNS tại máy chủ và tên cần phân giải đã cấu hình.'
    : 'Kiểm tra phân giải hostname tại nguồn giám sát; chưa truy vấn trực tiếp máy chủ DNS đã chỉ định.';
};
export function categoryCards(devices, incidents) {
  return `<div class="target-categories">${Object.entries(categories).map(([category, label]) => {
    const rows = scopedDevices(devices, category), counts = networkSummary(rows);
    const ids = new Set(rows.map(d => d.id));
    const open = incidents.filter(i => ids.has(i.device_id) && !i.recovered_at).length;
    return `<a href="#${category}" class="target-category-card"><div class="target-category-heading"><span class="category-mark ${category}" aria-hidden="true">${category === 'infrastructure' ? '▤' : '◎'}</span><div><h2>${e(label)}</h2><p>${category === 'infrastructure' ? 'Router, Switch, Firewall, máy chủ, máy ảo' : 'Website, API, Database, DNS, SSH, TLS'}</p></div><span class="category-total num">${counts.total}</span></div><div class="category-health"><span><b class="num">${counts.online}</b> phép đo đạt</span><span class="${counts.offline ? 'red' : ''}"><b class="num">${counts.offline}</b> không đạt</span><span><b class="num">${open}</b> sự cố mở</span></div><div class="category-foot"><span>${counts.unknown} chưa đo · ${counts.disabled} tạm dừng · ${counts.unauthorized} chưa cấp phép</span><strong>Quản lý →</strong></div></a>`;
  }).join('')}</div>`;
}
