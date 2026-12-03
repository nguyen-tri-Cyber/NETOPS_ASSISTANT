const { test } = require('node:test');
const assert = require('node:assert/strict');

test('diagnostic inputs survive rerender, tool switches and device switches independently', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const workspace = await import('../services/frontend/portal/monitoring-workspace.js');
  Object.assign(s, { connected: true, role: 'admin', selected: '1', monitoringTab: 'tools',
    diagnosticDrafts: {}, diagnostics: [], diagnosticError: '', observabilityError: '',
    devices: [{ id: 1, name: 'Router', service_type: 'https', authorized: true, enabled: true },
      { id: 2, name: 'DNS', service_type: 'dns', authorized: true, enabled: true }] });
  const edit = (name, value) => workspace.updateDiagnosticDraft({ name, value });
  edit('protocol', 'https');
  edit('port', '8443');
  edit('path', '/health');
  let html = workspace.monitoringWorkspace();
  assert.match(html, /value="https" selected/);
  assert.match(html, /name="port"[^>]*value="8443"/);
  assert.match(html, /name="path"[^>]*value="\/health"/);
  edit('protocol', 'tcp');
  edit('port', '22');
  edit('protocol', 'https');
  assert.match(workspace.monitoringWorkspace(), /name="port"[^>]*value="8443"/);
  s.selected = '2';
  edit('path', '/example.org');
  assert.match(workspace.monitoringWorkspace(), /name="path"[^>]*value="\/example.org"/);
  s.selected = '1';
  html = workspace.monitoringWorkspace();
  assert.match(html, /name="path"[^>]*value="\/health"/);
  edit('path', '');
  assert.match(workspace.monitoringWorkspace(), /name="path"[^>]*value=""/);
  edit('path', '/"><script>');
  assert.doesNotMatch(workspace.monitoringWorkspace(), /<script>/);
});

test('failed diagnostic retains submitted fields through busy and error renders', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { runDiagnostic, monitoringWorkspace } = await import('../services/frontend/portal/monitoring-workspace.js');
  Object.assign(s, { connected: true, role: 'admin', selected: '1', monitoringTab: 'tools',
    diagnosticDrafts: {}, diagnostics: [], diagnosticBusy: false, diagnosticError: '', observabilityError: '',
    devices: [{ id: 1, name: 'Router', service_type: 'https', authorized: true, enabled: true }] });
  const previous = { document: global.document, FormData: global.FormData, fetch: global.fetch };
  const values = { protocol: 'tls', port: '9443', path: '/ready' };
  global.document = { getElementById: () => ({ reportValidity: () => true }) };
  global.FormData = class { get(name) { return values[name]; } };
  const renders = [];
  global.fetch = async () => new Response('{}', { status: 422 });
  try {
    await runDiagnostic(() => renders.push(monitoringWorkspace()));
    assert.equal(s.diagnosticBusy, false);
    assert.ok(s.diagnosticError);
    assert.ok(renders.length >= 2);
    for (const html of renders) {
      assert.match(html, /value="tls" selected/);
      assert.match(html, /name="port"[^>]*value="9443"/);
      assert.match(html, /name="path"[^>]*value="\/ready"/);
    }
  } finally { Object.assign(global, previous); }
});
