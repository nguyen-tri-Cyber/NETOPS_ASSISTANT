const { test } = require('node:test');
const assert = require('node:assert/strict');

test('send clears the composer, retains both turns, and sends completed context to the next request', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { diagnose } = await import('../services/frontend/portal/data.js');
  const previousFetch = global.fetch, previousDocument = global.document;
  global.document = { getElementById: () => null };
  Object.assign(state, {aiMessages: [], aiBusy: false, token: 'test', csrf: 'test', connected: true,
    role: 'admin', aiQuestion: 'First question', evidenceDevice: '', incidentContext: null});
  const bodies = [];
  global.fetch = async (_url, options) => {
    bodies.push(JSON.parse(options.body));
    return new Response(`event: delta\ndata: ${JSON.stringify({text: `Answer ${bodies.length}`})}\n\nevent: usage\ndata: {"provider":"zoho","model":"actual-zoho-model","simulated":false}\n\nevent: done\ndata: {"status":"ok"}\n\n`, {headers: {'content-type': 'text/event-stream'}});
  };
  try {
    const first = diagnose(() => {}, state.aiQuestion);
    assert.equal(state.aiQuestion, '');
    state.aiQuestion = 'Draft while generating';
    await first;
    assert.equal(state.aiQuestion, 'Draft while generating');
    state.aiQuestion = 'Follow-up';
    await diagnose(() => {}, state.aiQuestion);
    assert.equal(state.aiQuestion, '');
    assert.equal(state.aiMessages.length, 4);
    assert.deepEqual(state.aiMessages.map(m => m.role), ['user', 'assistant', 'user', 'assistant']);
    assert.equal(state.aiMessages[1].content, 'Answer 1');
    assert.equal(state.aiMessages[3].content, 'Answer 2');
    assert.equal(state.aiMessages[3].usage.model, 'actual-zoho-model');
    assert.deepEqual(bodies[1].messages, [
      {role: 'user', content: 'First question'}, {role: 'assistant', content: 'Answer 1'},
    ]);
  } finally {global.fetch = previousFetch; global.document = previousDocument;}
});

test('failed replies remain visible as errors and are excluded from the next model context', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { diagnose } = await import('../services/frontend/portal/data.js');
  const previousFetch = global.fetch, previousDocument = global.document;
  global.document = {getElementById: () => null};
  Object.assign(state, {aiMessages: [], aiBusy: false, aiQuestion: 'Try this', evidenceDevice: '', incidentContext: null});
  const bodies = [];
  global.fetch = async (_url, options) => {
    bodies.push(JSON.parse(options.body));
    return bodies.length === 1 ? new Response('{}', {status:503}) :
      new Response('event: delta\ndata: {"text":"Recovered"}\n\nevent: done\ndata: {"status":"ok"}\n\n');
  };
  try {
    await diagnose(() => {}, 'Try this');
    assert.equal(state.aiMessages[1].status, 'error');
    assert(state.aiMessages[1].notice.length > 0);
    await diagnose(() => {}, 'Try again');
    assert.deepEqual(bodies[1].messages, []);
    assert.equal(state.aiMessages[3].content, 'Recovered');
  } finally {global.fetch = previousFetch; global.document = previousDocument;}
});

test('new conversation aborts an old response and prevents it from reappearing', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { diagnose, clearConversation } = await import('../services/frontend/portal/data.js');
  assert.equal(typeof clearConversation, 'function');
  const previousFetch = global.fetch, previousDocument = global.document;
  global.document = {getElementById: () => null};
  Object.assign(state, {aiMessages: [], aiBusy: false, aiQuestion: 'Hello'});
  let release;
  global.fetch = () => new Promise(resolve => {release = resolve;});
  try {
    const pending = diagnose(() => {}, 'Hello');
    clearConversation(() => {});
    release(new Response('event: delta\ndata: {"text":"Old answer"}\n\nevent: done\ndata: {"status":"ok"}\n\n'));
    await pending;
    assert.deepEqual(state.aiMessages, []);
    assert.equal(state.aiBusy, false);
    assert.equal(state.answer, '');
  } finally {global.fetch = previousFetch; global.document = previousDocument;}
});
