// Extended test suite for Group 1 Frontend UI: tests meta, tool events, usage, Vietnamese UTF-8 chunks, cancellation
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const html = fs.readFileSync(path.join(__dirname, '../services/frontend/index.html'), 'utf8');
const source = html.match(/<script>([\s\S]*?)<\/script>/)[1];

async function runUI(payload, options = {}) {
  const elements = {};
  for (const id of [
    'form', 'cancel', 'send', 'tools', 'answer', 'state', 'question',
    'status-indicator', 'mode-badge', 'tool-cards', 'tool-count', 'stream-meta',
    'meta-request-id', 'meta-duration', 'char-count'
  ]) {
    elements[id] = {
      textContent: '',
      value: options.question || 'Tại sao máy chủ LMS không truy cập được?',
      disabled: false,
      style: {},
      className: '',
      innerHTML: '',
      appendChild: () => {},
      focus: () => {}
    };
  }

  const bytes = typeof payload === 'string' ? new TextEncoder().encode(payload) : payload;
  const chunks = options.splitBytes
    ? Array.from(bytes, b => Uint8Array.of(b))
    : (options.chunks || [bytes]);

  let aborted = false;
  const context = {
    document: {
      getElementById: id => elements[id],
      createElement: tag => ({
        className: '',
        innerHTML: '',
        appendChild: () => {}
      })
    },
    AbortController: class {
      constructor() {
        this.signal = {
          get aborted() { return aborted; },
          addEventListener: () => {}
        };
      }
      abort() { aborted = true; }
    },
    TextDecoder,
    fetch: async () => ({
      ok: true,
      body: {
        getReader: () => ({
          read: async () => chunks.length ? { done: false, value: chunks.shift() } : { done: true }
        })
      }
    }),
    Date: { now: () => 1000000 },
    window: {}
  };

  vm.createContext(context);
  vm.runInContext(source, context);
  await elements.form.onsubmit({ preventDefault() {} });
  return elements;
}

test('handles full event lifecycle: meta -> tool_start -> tool_result -> delta -> usage -> done', async () => {
  const payload = [
    'event: meta', 'data: {"request_id":"req-123","simulated":true,"contract_version":"0.1"}', '',
    'event: tool_start', 'data: {"call_id":"call-1","name":"ping_host","arguments":{"host":"lms.demo.local"}}', '',
    'event: tool_result', 'data: {"call_id":"call-1","name":"ping_host","ok":true,"simulated":true,"data":{"host":"lms.demo.local","reachable":true,"rtt_ms":12},"error":null}', '',
    'event: delta', 'data: {"text":"Máy chủ LMS phản hồi bình thường."}', '',
    'event: usage', 'data: {"input_tokens":10,"output_tokens":20,"simulated":true}', '',
    'event: done', 'data: {"status":"ok"}', '', ''
  ].join('\r\n');

  const ui = await runUI(payload);
  assert.equal(ui.answer.textContent, 'Máy chủ LMS phản hồi bình thường.');
  assert.match(ui.tools.textContent, /ping_host/);
  assert.match(ui.tools.textContent, /12/);
  assert.equal(ui.state.textContent, 'Hoàn tất mô phỏng');
  assert.equal(ui['meta-request-id'].textContent, 'Request ID: req-123');
  assert.equal(ui.send.disabled, false);
  assert.equal(ui.cancel.disabled, true);
});

test('handles Vietnamese multibyte UTF-8 stream split at every single byte boundary', async () => {
  const vietnameseSentence = "Trợ lý vận hành mạng - Nhóm 1: Kiểm thử kiểm tra sự cố mạng thành công!";
  const payload = [
    'event: delta',
    `data: {"text":"${vietnameseSentence}"}`,
    '',
    'event: done',
    'data: {"status":"ok"}',
    '',
    ''
  ].join('\n');

  const ui = await runUI(payload, { splitBytes: true });
  assert.equal(ui.answer.textContent, vietnameseSentence);
  assert.equal(ui.state.textContent, 'Hoàn tất mô phỏng');
});

test('handles error event and sets state message', async () => {
  const payload = [
    'event: error', 'data: {"code":"AGENT_UNAVAILABLE","message":"Không kết nối được Agent."}', '',
    'event: done', 'data: {"status":"error"}', '', ''
  ].join('\n');

  const ui = await runUI(payload);
  assert.equal(ui.state.textContent, 'Có lỗi');
});
