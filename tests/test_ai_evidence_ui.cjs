const { test } = require('node:test');
const assert = require('node:assert/strict');

test('portal times and tool evidence use Vietnam time with explicit offset', async () => {
  const { formatTime } = await import('../services/frontend/portal/core.mjs');
  const { toolCards } = await import('../services/frontend/portal/chat-view.js');
  assert.match(formatTime('2026-12-03T14:03:00Z'), /21:03:00/);
  assert.match(formatTime('2026-12-03T14:03:00Z'), /UTC\+7/);
  const html = toolCards([{ name: 'dns_lookup', ok: false, data: {
    error_code: 'DNS_RESOLUTION_FAILED', error_kind: 'measurement', measured_at: '2026-12-03T14:03:00Z',
  } }, { name: 'evidence_references', ok: true, data: { observations: { 'check-42': 'DNS failed <script>' } } }]);
  assert.match(html, /DNS_RESOLUTION_FAILED/);
  assert.match(html, /21:03:00/);
  assert.match(html, /\[check-42\]/);
  assert.doesNotMatch(html, /<script>/);
});

test('evidence validation notice remains visible after summary and completion', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { diagnose } = await import('../services/frontend/portal/data.js');
  const previous = { fetch: global.fetch, document: global.document };
  global.document = { getElementById: () => null };
  Object.assign(state, { aiBusy: false, aiMessages: [], aiQuestion: '', evidenceDevice: '', incidentContext: null });
  global.fetch = async () => new Response(
    'event: notice\ndata: {"message":"Phản hồi AI không đạt kiểm tra bằng chứng."}\n\n' +
    'event: delta\ndata: {"text":"[check-42] DNS_RESOLUTION_FAILED"}\n\n' +
    'event: done\ndata: {"status":"ok"}\n\n');
  try {
    await diagnose(() => {}, 'Phân tích DNS');
    const answer = state.aiMessages.at(-1);
    assert.equal(answer.status, 'done');
    assert.match(answer.notice, /không đạt kiểm tra/);
    assert.match(answer.content, /\[check-42\]/);
  } finally { Object.assign(global, previous); }
});
