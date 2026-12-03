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
