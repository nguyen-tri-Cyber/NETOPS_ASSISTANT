// Exercises the shipped UI handler without a network service or npm packages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const html = fs.readFileSync(path.join(__dirname, '../services/frontend/index.html'), 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];

test('real stream is labeled real on completion', async () => {
  const result = await runUI('event: meta\ndata: {"simulated":false}\n\nevent: done\ndata: {"status":"ok"}\n\n');
  assert.match(result.state.textContent, /thật/i);
});

async function runUI(payload, splitBytes = false) {
  const elements = {};
  for (const id of ['form', 'cancel', 'send', 'tools', 'answer', 'state', 'question']) {
    elements[id] = { textContent: '', value: 'DNS', disabled: false };
  }
  const bytes = new TextEncoder().encode(payload);
  const chunks = splitBytes ? Array.from(bytes, byte => Uint8Array.of(byte)) : [bytes];
  const context = {
    document: { getElementById: id => elements[id] },
    AbortController, TextDecoder,
    fetch: async () => ({
      ok: true,
      body: { getReader: () => ({
        read: async () => chunks.length ? { done: false, value: chunks.shift() } : { done: true },
      }) },
    }),
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  await elements.form.onsubmit({ preventDefault() {} });
  return elements;
}

for (const [name, newline] of [['LF', '\n'], ['CRLF', '\r\n'], ['CR', '\r']]) {
  test(`renders UTF-8 SSE with ${name}, including byte boundaries`, async () => {
    const payload = [
      'event: delta', 'data: {"text":"Chẩn đoán mạng"}', '',
      'event: done', 'data: {"status":"ok"}', '', '',
    ].join(newline);
    const ui = await runUI(payload, true);
    assert.equal(ui.answer.textContent, 'Chẩn đoán mạng');
    assert.equal(ui.state.textContent, 'Hoàn tất mô phỏng');
    assert.equal(ui.send.disabled, false);
  });
}

test('reports a stream that ends without done', async () => {
  const ui = await runUI('event: delta\ndata: {"text":"Một phần"}\n\n');
  assert.equal(ui.answer.textContent, 'Một phần');
  assert.match(ui.state.textContent, /Luồng kết thúc bất thường/);
});

test('renders tool output as text and handles multiline data', async () => {
  const ui = await runUI([
    'event: tool_result', 'data: {"name":"ping_host",',
    'data: "data":{"host":"<img src=x>"}}', '',
    'event: done', 'data: {"status":"error"}', '', '',
  ].join('\r\n'));
  assert.match(ui.tools.textContent, /<img src=x>/);
  assert.equal(ui.state.textContent, 'Có lỗi');
});
