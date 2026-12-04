import { categories, scopedDevices, categoryOf } from './targets.mjs';

export function overviewLatencySelection(state) {
  const workspace = scopedDevices(state.devices, state.targetCategory);
  const category = Object.hasOwn(categories, state.overviewCategory)
    ? state.overviewCategory
    : workspace.some(d => categoryOf(d) === 'infrastructure') ? 'infrastructure' : 'services';
  const devices = scopedDevices(workspace, category);
  const device = devices.find(d => String(d.id) === String(state.overviewDevice))
    || devices.find(d => d.status === 'offline') || devices[0];
  return { category, devices, device };
}

export function latencyTitle(device) {
  return ({
    icmp: 'RTT ping',
    http: 'Thời gian phản hồi HTTP',
    https: 'Thời gian phản hồi HTTPS',
    tcp: 'Thời gian kết nối TCP',
    dns: 'Thời gian truy vấn DNS',
    tls: 'Thời gian bắt tay TLS',
  })[device?.service_type] || 'Độ trễ theo mục tiêu';
}
