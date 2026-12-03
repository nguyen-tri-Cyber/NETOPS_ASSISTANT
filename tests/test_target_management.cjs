const { test } = require('node:test');
const assert = require('node:assert/strict');

test('business categories ignore permission scope and distinguish kind from protocol', async () => {
  const { scopedDevices, kindLabel, categoryOf, measurementHelp, categoryCards } = await import('../services/frontend/portal/targets.mjs');
  const router = { id:1, name:'Router', service_type:'https', target_scope:'public_web', target_category:'infrastructure', target_kind:'router', status:'online', enabled:true, authorized:true };
  const api = { id:2, name:'Internal API', service_type:'https', target_scope:'network', target_category:'services', target_kind:'api', status:'offline', enabled:true, authorized:true };
  assert.equal(categoryOf(router), 'infrastructure');
  assert.equal(kindLabel(api), 'API');
  assert.deepEqual(scopedDevices([router, api], 'services'), [api]);
  assert.match(measurementHelp({target_kind:'database', service_type:'tcp'}), /chưa kiểm tra truy vấn/);
  const html = categoryCards([router, api], [{device_id:2, recovered_at:null}]);
  assert.match(html, /Hạ tầng mạng/);
  assert.match(html, /Dịch vụ &amp; Website/);
  assert.match(html, /href="#infrastructure"/);
});

test('workspace combines business type with protocol, status and text, without leaking other category', async () => {
  const { state:s } = await import('../services/frontend/portal/state.js');
  const { devicesView } = await import('../services/frontend/portal/network-views.js');
  Object.assign(s, {targetCategory:'services', deviceKind:'api', deviceService:'https', deviceStatus:'', query:'', devices:[
    {id:1,name:'Router',host:'router.local',service_type:'https',target_category:'infrastructure',target_kind:'router'},
    {id:2,name:'Internal API',host:'api.local',service_type:'https',target_category:'services',target_kind:'api'},
    {id:3,name:'Website',host:'web.local',service_type:'https',target_category:'services',target_kind:'website'},
  ]});
  const html = devicesView();
  assert.match(html, /Internal API/);
  assert.doesNotMatch(html, /router\.local|web\.local/);
  assert.match(html, /id="device-kind"/);
  assert.match(html, /value="api" selected/);
  Object.assign(s, {targetCategory:'', deviceKind:''});
});
