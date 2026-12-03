const { test } = require('node:test');
const assert = require('node:assert/strict');

const devices = [
  { id: 1, name: 'Portal', host: 'portal.example', service_type: 'https', port: 443, enabled: true, authorized: true, status: 'online' },
  { id: 2, name: 'Portal alternate', host: 'alt.example', service_type: 'https', port: 8443, enabled: true, authorized: true, status: 'offline' },
  { id: 3, name: 'Portal HTTP', host: 'http.example', service_type: 'http', port: 80, enabled: true, authorized: true, status: 'online' },
  { id: 4, name: 'DNS', host: 'dns.example', service_type: 'dns', enabled: true, authorized: true, status: 'online' },
];

test('service filter matches exact protocol and combines with query and status', async () => {
  const { filterDevices } = await import('../services/frontend/portal/core.mjs');
  assert.deepEqual(filterDevices(devices, '', '', 'https').map(d => d.id), [1, 2]);
  assert.deepEqual(filterDevices(devices, '', '', 'http').map(d => d.id), [3]);
  assert.deepEqual(filterDevices(devices, 'Portal', 'offline', 'https').map(d => d.id), [2]);
  assert.equal(filterDevices(devices, 'DNS', '', 'https').length, 0);
  assert.equal(filterDevices(devices, '', '', 'tls').length, 0);
  assert.equal(filterDevices(devices, '', '', '').length, 4);
});

test('device list retains selected service and shows filtered counts and empty result', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { devicesView } = await import('../services/frontend/portal/network-views.js');
  Object.assign(s, { devices, query: '', deviceStatus: '', deviceService: 'https' });
  const html = devicesView();
  assert.match(html, /id="device-service"/);
  assert.match(html, /value="https" selected/);
  assert.match(html, /2 \/ 4 thiết bị/);
  assert.match(html, /Portal alternate/);
  assert.doesNotMatch(html, /http\.example/);
  s.query = 'DNS';
  const empty = devicesView();
  assert.match(empty, /Không có thiết bị phù hợp/);
  assert.match(empty, /data-action="clear-device-filter"/);
  assert.match(empty, /value="https" selected/);
});
