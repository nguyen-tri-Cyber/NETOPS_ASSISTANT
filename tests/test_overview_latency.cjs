const { test } = require('node:test');
const assert = require('node:assert/strict');

const devices = [
  {id:1,name:'Router <A>',host:'router.local',service_type:'icmp',target_category:'infrastructure',target_kind:'router',enabled:true,authorized:true,status:'online'},
  {id:2,name:'Website B',host:'web.local',service_type:'https',target_category:'services',target_kind:'website',enabled:true,authorized:true,status:'online'},
];

test('overview latency separates categories and labels the selected protocol', async () => {
  const {state:s} = await import('../services/frontend/portal/state.js');
  const {overviewLatencyPanel} = await import('../services/frontend/portal/network-views.js');
  Object.assign(s, {devices, targetCategory:'', overviewCategory:'infrastructure', overviewDevice:'1', overviewChecks:[], overviewChecksLoading:false});
  let html = overviewLatencyPanel();
  assert.match(html, /id="overview-category"/);
  assert.match(html, /RTT ping/);
  assert.match(html, /Router &lt;A&gt;/);
  assert.doesNotMatch(html, /Website B/);
  s.overviewCategory='services'; s.overviewDevice='2';
  html = overviewLatencyPanel();
  assert.match(html, /Thời gian phản hồi HTTPS/);
  assert.match(html, /Website B/);
  assert.doesNotMatch(html, /Router &lt;A&gt;/);
});

test('an empty group never shows a different group or stale chart', async () => {
  const {state:s} = await import('../services/frontend/portal/state.js');
  const {overviewLatencyPanel} = await import('../services/frontend/portal/network-views.js');
  Object.assign(s, {devices:[devices[1]], targetCategory:'', overviewCategory:'infrastructure', overviewDevice:'2', overviewChecks:[{device_id:2,checked_at:new Date().toISOString(),latency_ms:9876}], overviewChecksLoading:false});
  const html = overviewLatencyPanel();
  assert.match(html, /Chưa có mục tiêu/);
  assert.doesNotMatch(html, /Website B|<svg class="chart"|data-action="history"/);
  assert.match(html, /id="overview-device"[^>]*disabled/);
});

test('default picks the available group and a router measured with HTTPS is labeled HTTPS', async () => {
  const {overviewLatencySelection, latencyTitle} = await import('../services/frontend/portal/overview-latency.mjs');
  assert.equal(overviewLatencySelection({devices:[devices[1]],targetCategory:'',overviewCategory:'',overviewDevice:''}).category, 'services');
  const selected = overviewLatencySelection({devices:[{...devices[0],service_type:'https'},devices[1]],targetCategory:'',overviewCategory:'infrastructure',overviewDevice:'2'});
  assert.equal(selected.device.id, 1);
  assert.equal(latencyTitle(selected.device), 'Thời gian phản hồi HTTPS');
});

test('changing group clears pending checks and ignores the previous response', async () => {
  const {state:s} = await import('../services/frontend/portal/state.js');
  const {loadOverviewChecks, changeOverviewCategory} = await import('../services/frontend/portal/data.js');
  Object.assign(s, {devices,targetCategory:'',overviewCategory:'infrastructure',overviewDevice:'1',overviewChecks:[],page:'overview',token:''});
  const originalFetch = global.fetch;
  let release;
  global.fetch = async url => {
    if (url.includes('/devices/1/')) return new Promise(resolve => {release = () => resolve(new Response(JSON.stringify([{device_id:1,latency_ms:100}])));});
    return new Response(JSON.stringify([{device_id:2,latency_ms:3}]));
  };
  try {
    const pending = loadOverviewChecks('1', () => {});
    await changeOverviewCategory('services', () => {});
    assert.equal(s.overviewDevice, '2');
    release(); await pending;
    assert.deepEqual(s.overviewChecks, [{device_id:2,latency_ms:3}]);
    s.devices=[devices[1]];
    await changeOverviewCategory('infrastructure', () => {});
    assert.equal(s.overviewDevice, '');
    assert.deepEqual(s.overviewChecks, []);
    assert.equal(s.overviewChecksLoading, false);
  } finally { global.fetch = originalFetch; }
});
