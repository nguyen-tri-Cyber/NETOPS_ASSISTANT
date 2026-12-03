const { test } = require('node:test');
const assert = require('node:assert/strict');

test('admin form creates public HTTPS targets and switches network targets without server configuration', async () => {
  const originalDocument = global.document, originalFormData = global.FormData, originalFetch = global.fetch;
  let form;
  const attributes = new Map();
  const button = { disabled: false };
  const error = { focus() {} };
  const dialog = {
    open: false, addEventListener() {}, setAttribute(k, v) { attributes.set(k, v); },
    getAttribute(k) { return attributes.get(k); }, querySelectorAll() { return []; },
    showModal() { this.open = true; }, close() { this.open = false; },
    querySelector(selector) { return selector === 'form' ? form : selector === '.form-error' ? error : { focus() {} }; },
    set innerHTML(html) {
      const elements = {};
      for (const [, attrs] of html.matchAll(/<input\b([^>]+)>/g)) {
        const name = attrs.match(/name="([^"]+)"/)?.[1];
        if (name) elements[name] = { value: attrs.match(/value="([^"]*)"/)?.[1] || '', checked: /\bchecked\b/.test(attrs) };
      }
      for (const [, name, body] of html.matchAll(/<select name="([^"]+)">([\s\S]*?)<\/select>/g)) {
        const options = [...body.matchAll(/<option value="([^"]+)"([^>]*)>/g)].map(([, value, attrs]) => ({ value, selected: /\bselected\b/.test(attrs), disabled: false }));
        const select = { options, value: (options.find(o => o.selected) || options[0]).value };
        Object.defineProperty(select, 'selectedOptions', { get: () => options.filter(o => o.value === select.value) });
        elements[name] = select;
      }
      form = { elements, querySelector() { return button; } };
    },
  };
  global.document = { activeElement: null, getElementById: id => id === 'dialog' ? dialog : { focus() {} } };
  global.FormData = class {
    constructor(f) { this.form = f; }
    *[Symbol.iterator]() { for (const [name, field] of Object.entries(this.form.elements)) yield [name, field.value]; }
  };
  const requests = [];
  global.fetch = async (url, options) => { requests.push({ url, data: JSON.parse(options.body), method: options.method }); return new Response('{}'); };
  try {
    const { state } = await import('../services/frontend/portal/state.js');
    Object.assign(state, { connected: true, role: 'admin' });
    const { deviceDialog } = await import('../services/frontend/portal/dialogs.js');
    const saved = [];
    deviceDialog(null, async text => saved.push(text));
    form.elements.name.value = 'New website';
    form.elements.host.value = 'public.example';
    form.elements.authorized.checked = true;
    await form.onsubmit({ preventDefault() {} });
    assert.equal(requests[0].method, 'POST');
    assert.equal(requests[0].data.target_scope, 'public_web');
    assert.equal(requests[0].data.service_type, 'https');
    assert.equal(requests[0].data.port, 443);
    assert.equal(requests[0].data.timeout_seconds, 10);
    assert.equal(requests[0].data.authorized, true);
    assert.equal(dialog.open, false);
    deviceDialog({ id: 14, name: 'Old website', host: 'public.example', service_type: 'tcp', port: 22,
      path: '/', interval_seconds: 60, timeout_seconds: 10, enabled: true, authorized: true, target_scope: 'network' }, async text => saved.push(text));
    form.elements.target_scope.value = 'public_web';
    form.elements.target_scope.onchange();
    await form.onsubmit({ preventDefault() {} });
    assert.equal(requests[1].method, 'PUT');
    assert.equal(requests[1].data.target_scope, 'public_web');
    assert.equal(requests[1].data.service_type, 'https');
    assert.equal(requests[1].data.port, 443);
    assert.equal(saved.length, 2);
  } finally {
    global.document = originalDocument; global.FormData = originalFormData; global.fetch = originalFetch;
  }
});

test('measurement history explains blocked targets and escapes untrusted details', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { historyView } = await import('../services/frontend/portal/network-views.js');
  Object.assign(state, {
    selected: '14', hours: 0, historyLoading: false, historyError: '', metrics: [],
    devices: [{ id: 14, name: 'School', host: 'portal.example', service_type: 'https' }],
    checks: [{ ok: false, checked_at: new Date().toISOString(), error_code: 'TARGET_REJECTED',
      detail: 'Blocked DNS <script>alert(1)</script>', latency_ms: null }],
  });
  const html = historyView();
  assert.match(html, /TARGET_REJECTED/);
  assert.match(html, /Blocked DNS &lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.doesNotMatch(html, /<script>/);
});
