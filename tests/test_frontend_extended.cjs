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

test('renders real usage metrics, read_log summary, and escaped security block notice', async () => {
  const appendedLiveCards = [];
  const makeEl = (extra = {}) => ({
    textContent: '',
    value: '',
    disabled: false,
    style: {},
    className: '',
    innerHTML: '',
    appendChild: child => { if (extra.onAppend) extra.onAppend(child); },
    focus: () => {},
    ...extra
  });

  async function runRichTurn(payload) {
    const elements = {
      'form': makeEl(),
      'cancel': makeEl(),
      'send': makeEl(),
      'tools': makeEl(),
      'answer': makeEl(),
      'state': makeEl(),
      'question': makeEl({ value: 'Hãy đọc log sample và kiểm tra' }),
      'status-indicator': makeEl(),
      'mode-badge': makeEl(),
      'meta-request-id': makeEl(),
      'hero-section': makeEl(),
      'content-box': makeEl(),
      'main-scroll': makeEl(),
      'turn-1000000-source': makeEl(),
      'turn-1000000-caret': makeEl(),
      'turn-1000000-trace-status': makeEl(),
      'turn-1000000-trace-tbody': makeEl(),
      'turn-1000000-sum-log': makeEl(),
      'turn-1000000-ai-text': makeEl(),
      'turn-1000000-security-banner': makeEl({ style: { display: 'none' } }),
      'turn-1000000-metrics-bar': makeEl({ style: { display: 'none' } }),
      'turn-1000000-tools-live': makeEl({
        style: { display: 'none' },
        onAppend: child => appendedLiveCards.push(child)
      }),
    };

    const bytes = new TextEncoder().encode(payload);
    const context = {
      document: {
        getElementById: id => elements[id],
        createElement: () => makeEl()
      },
      AbortController: class {
        constructor() { this.signal = { aborted: false, addEventListener: () => {} }; }
        abort() {}
      },
      TextDecoder,
      fetch: async () => ({
        ok: true,
        body: { getReader: () => ({ read: async () => payload ? (() => { const v = bytes; payload = ''; return { done: false, value: v }; })() : { done: true } }) }
      }),
      Date: { now: () => 1000000 },
      window: {}
    };

    vm.createContext(context);
    vm.runInContext(source, context);
    await elements.form.onsubmit({ preventDefault() {} });
    return elements;
  }

  const realPayload = [
    'event: meta', 'data: {"request_id":"req-real-1","simulated":false,"contract_version":"0.1"}', '',
    'event: tool_start', 'data: {"call_id":"c1","name":"read_log","arguments":{"log_name":"sample"}}', '',
    'event: tool_result', 'data: {"call_id":"c1","name":"read_log","ok":true,"simulated":false,"data":{"log_name":"sample","matched_count":3,"lines":["E1","E2","E3"]},"error":null}', '',
    'event: delta', 'data: {"text":"Tóm tắt log sample."}', '',
    'event: usage', 'data: {"input_tokens":45,"output_tokens":18,"total_tokens":63,"cost_usd":0.000059,"model":"gemini-3.5-flash-lite","simulated":false}', '',
    'event: done', 'data: {"status":"ok"}', '', ''
  ].join('\n');

  const ui1 = await runRichTurn(realPayload);
  assert.equal(ui1['turn-1000000-sum-log'].textContent, 'sample (3 dòng)');
  assert.equal(ui1['turn-1000000-metrics-bar'].style.display, 'flex');
  assert.match(ui1['turn-1000000-metrics-bar'].innerHTML, /THẬT/);
  assert.match(ui1['turn-1000000-metrics-bar'].innerHTML, /45 in \/ 18 out/);
  assert.match(ui1['turn-1000000-metrics-bar'].innerHTML, /\$0\.000059/);
  assert.equal(ui1.state.textContent, 'Hoàn tất chế độ thật');

  appendedLiveCards.length = 0;
  const blockedPayload = [
    'event: meta', 'data: {"request_id":"req-blk-1","simulated":false,"contract_version":"0.1"}', '',
    'event: tool_result', 'data: {"call_id":"c2","name":"ping_host","ok":false,"simulated":false,"data":{},"error":{"code":"OUT_OF_ALLOWLIST","message":"blocked <img src=x onerror=alert(1)>"}}', '',
    'event: done', 'data: {"status":"blocked"}', '', ''
  ].join('\n');

  const ui2 = await runRichTurn(blockedPayload);
  assert.equal(ui2['turn-1000000-security-banner'].style.display, 'block');
  assert.match(ui2['turn-1000000-security-banner'].textContent, /Chặn bảo mật/);
  assert.match(ui2['turn-1000000-security-banner'].textContent, /OUT_OF_ALLOWLIST/);
  assert.equal(ui2.state.textContent, 'Đã chặn vì bảo mật');
  assert.equal(appendedLiveCards.length, 1);
  assert.doesNotMatch(appendedLiveCards[0].innerHTML, /<img/);
  assert.match(appendedLiveCards[0].innerHTML, /&lt;img/);

  const dnsErrPayload = [
    'event: meta', 'data: {"request_id":"req-dns-1","simulated":false,"contract_version":"0.1"}', '',
    'event: tool_result', 'data: {"call_id":"c3","name":"ping_host","ok":false,"simulated":false,"data":{},"error":"Không phân giải được tên miền \'lms.demo.local\': [Errno 11001] getaddrinfo failed"}', '',
    'event: done', 'data: {"status":"ok"}', '', ''
  ].join('\n');

  const ui3 = await runRichTurn(dnsErrPayload);
  assert.equal(ui3['turn-1000000-security-banner'].style.display, 'block');
  assert.match(ui3['turn-1000000-security-banner'].textContent, /Lỗi thực thi/);
  assert.doesNotMatch(ui3['turn-1000000-security-banner'].textContent, /Chặn bảo mật/);
});
