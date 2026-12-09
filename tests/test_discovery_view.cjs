const {test}=require('node:test');
const assert=require('node:assert/strict');

test('inventory renders escaped evidence, uncertainty and explicit registration review',async()=>{
  const {inventoryMarkup,historyMarkup,locationText}=await import('../services/frontend/portal/discovery-view.mjs');
  const asset={id:7,scope_id:1,mac:'00:11:22:33:44:55',stale:false,last_seen_at:'2026-12-04T12:00:00Z',monitoring_device_id:9,
    monitoring_host:'192.0.2.1',ip_change_requires_review:true,latest:{ip:'192.0.2.2',hostname:'<img src=x onerror=alert(1)>',
    responsive:false,sources:['snmp.arp'],location:{status:'shared_port',candidates:[{switch_id:1,if_index:24,vlans:[20]}]}}};
  const html=inventoryMarkup({assets:[asset],selected:new Set([7])},{admin:true});
  assert.ok(html.includes('&lt;img'));
  assert.ok(!html.includes('<img src=x'));
  assert.ok(html.includes('ICMP không phản hồi'));
  assert.ok(html.includes('IP thay đổi: cần duyệt'));
  assert.ok(html.includes('Chưa xác minh kết nối trực tiếp'));
  assert.ok(locationText(asset.latest.location).includes('ifIndex 24'));
  assert.ok(!inventoryMarkup({assets:[asset]},{admin:false}).includes('data-action="discovery-enroll"'));
  assert.ok(historyMarkup({...asset,observations:[{id:1,data:{evidence:[{hostname:'<script>x</script>'}]}}]}).includes('&lt;script&gt;'));
});

test('retiring an expired IP–MAC binding is admin-only and stays visible as history', async () => {
  const {inventoryMarkup} = await import('../services/frontend/portal/discovery-view.mjs');
  const asset = {id:7, can_retire_binding:true, mac:'00:11:22:33:44:55', latest:{ip:'192.0.2.1'}};
  assert.match(inventoryMarkup({assets:[asset]},{admin:true}), /data-action="discovery-retire-binding"/);
  assert.doesNotMatch(inventoryMarkup({assets:[asset]},{admin:false}), /data-action="discovery-retire-binding"/);
  const retired = {...asset, can_retire_binding:false, binding_ended_at:'2026-12-09T09:20:00Z'};
  const html = inventoryMarkup({assets:[retired], selected:new Set([7])},{admin:true});
  assert.match(html, /Đã kết thúc liên kết IP–MAC/);
  assert.match(html, /data-action="discovery-enroll"[^>]* disabled/);
});

test('discovery shows partial failures and no seeded devices or implicit scan permission',async()=>{
  const {discoveryMarkup}=await import('../services/frontend/portal/discovery-view.mjs');
  const html=discoveryMarkup({scopes:[],jobs:[{id:1,scope_id:2,status:'partial',summary:{errors:[{device_id:3,code:'SNMP_TIMEOUT'}]}}]});
  assert.ok(html.includes('SNMP_TIMEOUT'));
  assert.ok(html.includes('Chưa có phạm vi khám phá mạng'));
  assert.ok(!html.includes('data-action="discovery-config"'));
});

test('discovery requests reject stale responses after logout and expose actionable API errors',async()=>{
  global.document={getElementById:()=>({addEventListener(){}}),addEventListener(){}};
  const {state,request}=await import('../services/frontend/portal/state.js');
  const {loadDiscovery,invalidateDiscovery,inventoryView}=await import('../services/frontend/portal/discovery.js');
  const original=global.fetch;const pending=[];
  state.connected=true;state.username='isolated';state.role='admin';
  global.fetch=()=>new Promise(resolve=>pending.push(resolve));
  const loading=loadDiscovery(()=>{});
  invalidateDiscovery();state.connected=false;
  for(const resolve of pending)resolve(new Response(JSON.stringify({scopes:[],jobs:[],assets:[{id:123456,latest:{}}]})));
  await loading;
  assert.ok(!inventoryView().includes('123456'));
  global.fetch=async()=>new Response(JSON.stringify({detail:'IP changed; reload inventory before confirming'}),{status:409});
  try{await assert.rejects(request('/inventory/enroll'),/IP changed/);}
  finally{global.fetch=original;invalidateDiscovery();}
});
