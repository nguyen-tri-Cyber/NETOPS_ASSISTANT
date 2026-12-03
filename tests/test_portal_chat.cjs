const { test } = require('node:test');
const assert = require('node:assert/strict');

test('chat uses fleet totals rather than the selected device sample and names the configured gateway', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { toolCards, chatView } = await import('../services/frontend/portal/chat-view.js');
  state.aiTools = [{name: 'monitoring_evidence', ok: true, source: 'postgresql', data: {
    scope: 'device', monitored_total: 60, inventory_total: 62, devices: [{id: 1}], open_incidents: 2,
  }}];
  state.services = {gateway: {available: true, mode: 'zoho'}};
  assert.match(toolCards(), /60 thiết bị đang giám sát/);
  assert.match(toolCards(), /62 đã khai báo/);
  assert.match(chatView(), /AI Gateway/);
  assert.doesNotMatch(chatView(), /Gemini Gateway/);
});

test('fleet evidence shows every device and separates measured states from paused and unauthorized devices', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { aiView } = await import('../services/frontend/portal/incident-views.js');
  Object.assign(state, {evidence: null, evidenceDevice: '', evidenceLoading: false, evidenceError: '', updated: '2026-12-03T10:00:00Z', devices: [
    {id: 1, name: '<VM online>', host: '192.168.1.10', service_type: 'tcp', port: 443, status: 'online', enabled: true, authorized: true},
    {id: 2, name: 'VM offline', service_type: 'icmp', status: 'offline', enabled: true, authorized: true},
    {id: 3, name: 'VM pending', service_type: 'tcp', status: 'unknown', enabled: true, authorized: true},
    {id: 4, name: 'VM paused', service_type: 'http', status: 'online', enabled: false, authorized: true},
    {id: 5, name: 'VM unapproved', service_type: 'tcp', status: 'online', enabled: true, authorized: false},
  ]});
  const html = aiView();
  assert.match(html, /data-fleet-status="total"[^>]*>5</);
  for (const status of ['online', 'offline', 'unknown', 'disabled', 'unauthorized'])
    assert.match(html, new RegExp(`data-fleet-status="${status}"[^>]*>1<`));
  assert.match(html, /&lt;VM online&gt;/);
  assert.doesNotMatch(html, /<VM online>/);
  assert.match(html, /TCP:443/);
  assert.match(html, /data-action="evidence" data-id="2"/);
  assert.match(html, /Đồng bộ/);
  state.devices = [];
  assert.match(aiView(), /Chưa có thiết bị/);
});
