const { test } = require('node:test');
const assert = require('node:assert/strict');

test('refresh removes a deleted AI target without losing the draft or conversation', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const data = await import('../services/frontend/portal/data.js');
  const { aiView } = await import('../services/frontend/portal/incident-views.js');
  const previous = { document: global.document, fetch: global.fetch };
  global.document = { getElementById: () => null };
  Object.assign(s, { loaded: true, devices: [{id:1,name:'Current',service_type:'https',enabled:true,authorized:true}],
    evidenceDevice:'19', incidentContext:{id:6,device_id:19,summary:'old incident'},
    evidence:{evidence:{device_id:19,service_type:'https',checks:[{error_code:'OLD_DNS_ERROR'}]},assessment:{}},
    evidenceError:'', evidenceLoading:false, aiBusy:false, aiQuestion:'Keep this draft',
    aiMessages:[{role:'user',content:'Old request',status:'done',contextKey:'19:6'},
      {role:'assistant',content:'Old answer',status:'done',contextKey:'19:6'}],
    incidents:[], aiContextNotice:'' });
  try {
    data.reconcileEvidenceContext();
    assert.equal(s.evidenceDevice, '');
    assert.equal(s.incidentContext, null);
    assert.equal(s.evidence, null);
    assert.equal(s.aiQuestion, 'Keep this draft');
    assert.equal(s.aiMessages.length, 2);
    assert.ok(s.aiContextNotice);
    const html = aiView();
    assert.doesNotMatch(html, /Ngữ cảnh: Sự cố #6|OLD_DNS_ERROR/);
    assert.match(html, /Tổng quan tất cả thiết bị/);
    let body;
    global.fetch = async (_url, options) => {
      body = JSON.parse(options.body);
      return new Response('event: delta\ndata: {"text":"Current fleet"}\n\nevent: done\ndata: {"status":"ok"}\n\n');
    };
    await data.diagnose(() => {}, 'Current question');
    assert.equal(body.device_id, undefined);
    assert.equal(body.incident_id, undefined);
    assert.deepEqual(body.messages, []);
  } finally { Object.assign(global, previous); }
});

test('refresh of an existing target updates evidence and preserves conversation and draft', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { loadEvidence } = await import('../services/frontend/portal/data.js');
  const previous = { document: global.document, fetch: global.fetch };
  global.document = { getElementById: () => null };
  Object.assign(s, { evidenceDevice:'1', incidentContext:null, aiBusy:false, aiQuestion:'Draft',
    aiMessages:[{role:'user',content:'Keep conversation',status:'done'}],
    evidence:{evidence:{device_id:1,checks:[{id:1}]},assessment:{}}, aiTools:[{name:'previous'}] });
  global.fetch = async () => new Response(JSON.stringify({evidence:{device_id:1,checks:[{id:2}]},assessment:{}}));
  try {
    await loadEvidence('1', null, () => {}, {refresh:true});
    assert.equal(s.evidence.evidence.checks[0].id, 2);
    assert.equal(s.aiQuestion, 'Draft');
    assert.equal(s.aiMessages.length, 1);
    assert.equal(s.aiTools.length, 1);
  } finally { Object.assign(global, previous); }
});

test('incident deleted between refresh and send gives a specific error and clears only incident context', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { diagnose } = await import('../services/frontend/portal/data.js');
  const previous = { document: global.document, fetch: global.fetch };
  global.document = { getElementById: () => null };
  Object.assign(s, { loaded:true, devices:[{id:1,enabled:true,authorized:true}], incidents:[],
    evidenceDevice:'1', incidentContext:{id:6,device_id:1}, aiBusy:false, aiMessages:[], aiContextNotice:'' });
  global.fetch = async () => new Response(JSON.stringify({detail:{code:'AI_INCIDENT_NOT_FOUND'}}), {status:404});
  try {
    await diagnose(() => {}, 'Analyze');
    assert.equal(s.incidentContext, null);
    assert.equal(s.evidenceDevice, '1');
    assert.match(s.aiMessages.at(-1).notice, /Sự cố/);
    assert.ok(s.aiContextNotice);
  } finally { Object.assign(global, previous); }
});

test('a removed target aborts its pending reply and keeps a newly typed draft', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { diagnose, reconcileEvidenceContext } = await import('../services/frontend/portal/data.js');
  const previous = { document: global.document, fetch: global.fetch };
  global.document = { getElementById: () => null };
  Object.assign(s, { loaded:true, devices:[{id:19,enabled:true,authorized:true}], incidents:[{id:6,device_id:19}],
    evidenceDevice:'19', incidentContext:{id:6,device_id:19}, aiBusy:false, aiMessages:[], aiContextNotice:'' });
  let release;
  global.fetch = () => new Promise(resolve => { release = resolve; });
  try {
    const pending = diagnose(() => {}, 'Analyze selected target');
    s.aiQuestion = 'Draft typed while waiting';
    s.devices = [];
    reconcileEvidenceContext();
    release(new Response('event: delta\ndata: {"text":"Stale conclusion"}\n\nevent: done\ndata: {"status":"ok"}\n\n'));
    await pending;
    assert.equal(s.evidenceDevice, '');
    assert.equal(s.aiBusy, false);
    assert.equal(s.aiQuestion, 'Draft typed while waiting');
    assert.doesNotMatch(s.aiMessages.at(-1).content, /Stale conclusion/);
  } finally { Object.assign(global, previous); }
});

test('an incident absent from the paginated list is not treated as deleted', async () => {
  const { state: s } = await import('../services/frontend/portal/state.js');
  const { reconcileEvidenceContext } = await import('../services/frontend/portal/data.js');
  Object.assign(s, { loaded:true, devices:[{id:19,enabled:true,authorized:true}], incidents:[],
    evidenceDevice:'19', incidentContext:{id:6,device_id:19} });
  assert.equal(reconcileEvidenceContext(), false);
  assert.equal(s.incidentContext.id, 6);
});
