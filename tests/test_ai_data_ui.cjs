const { test } = require('node:test');
const assert = require('node:assert/strict');

test('database read cards expose scope, timestamp, pagination and escaped records', async () => {
  const { toolCards } = await import('../services/frontend/portal/chat-view.js');
  const html = toolCards([{name:'query_data', ok:true, source:'postgresql', data:{
    resource:'devices', total:65, next_before_id:16, observed_at:'2026-12-03T14:00:00Z',
    query:{resource:'devices', limit:50}, records:[{id:65, name:'Portal <script>alert(1)</script>'}],
  }}]);
  assert.match(html, /Tra cứu dữ liệu hệ thống/);
  assert.match(html, /1\/65/);
  assert.match(html, /Còn trang tiếp/);
  assert.match(html, /21:00:00/);
  assert.match(html, /Bộ lọc và dữ liệu đã đọc/);
  assert.doesNotMatch(html, /<script>/);
});

test('next-page cursor and original filters survive long database answers in chat history', async () => {
  const { state } = await import('../services/frontend/portal/state.js');
  const { diagnose } = await import('../services/frontend/portal/data.js');
  const previous = {fetch:global.fetch, document:global.document};
  global.document = {getElementById:() => null};
  const query = {resource:'checks', device_id:42, ok:false, limit:50};
  Object.assign(state, {loaded:false, aiBusy:false, evidenceDevice:'', incidentContext:null,
    aiMessages:[{role:'user', content:'Lịch sử lỗi', status:'done', contextKey:':'},
      {role:'assistant', content:'Phép đo đã lưu. '.repeat(500) + ' before_id=16', status:'done', contextKey:':',
       tools:[{name:'query_data', ok:true, data:{resource:'checks', query, total:65, next_before_id:16}}]}]});
  let payload;
  global.fetch = async (url, options) => {
    payload = JSON.parse(options.body);
    return new Response('event: delta\ndata: {"text":"Trang tiếp theo"}\n\nevent: done\ndata: {"status":"ok"}\n\n');
  };
  try {
    await diagnose(() => {}, 'Xem trang tiếp theo');
    const content = payload.messages.at(-1).content;
    assert.ok(content.length <= 4000);
    assert.match(content, /"next_before_id":16/);
    assert.match(content, /"device_id":42/);
    assert.match(content, /"ok":false/);
  } finally {Object.assign(global, previous);}
});
