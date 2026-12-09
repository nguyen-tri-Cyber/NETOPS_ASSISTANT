const {test}=require('node:test');
const assert=require('node:assert/strict');

test('lab grid escapes evidence, distinguishes six states and has no power/Internet inference',async()=>{
  const {labMarkup}=await import('../services/frontend/portal/lab-view.mjs');
  const states=['responsive','no_response','unknown','stale','unmonitored','identity_review'];
  const room={id:1,name:'<script>room</script>',expected_count:40,counts:{assigned:6},assets:states.map((state,i)=>({
    id:i+1,state,hostname:'<img src=x onerror=alert(1)>',ip:'127.0.0.1',location:{candidates:[]}}))};
  const html=labMarkup({rooms:[room],room,selected:new Set([1])},{admin:true});
  assert.ok(html.includes('&lt;script&gt;room'));
  assert.ok(!html.includes('<img src=x'));
  for(const state of states)assert.ok(html.includes(`lab-${state}`));
  for(const label of ['Có phản hồi','Không phản hồi','Chưa xác định','Dữ liệu cũ','Chưa giám sát','Cần xác nhận định danh'])assert.ok(html.includes(label));
  assert.ok(html.includes('chưa đủ kết luận'));
  assert.ok(html.includes('data-action="lab-unassign"'));
  const viewer=labMarkup({rooms:[room],room},{admin:false});
  assert.ok(!viewer.includes('data-action="lab-unassign"'));
  assert.ok(!viewer.includes('data-action="lab-edit"'));
});

test('empty labs show no demo computers and ambiguous suggestions cannot be approved',async()=>{
  const {labMarkup}=await import('../services/frontend/portal/lab-view.mjs');
  assert.ok(labMarkup({rooms:[]}).includes('Chưa có phòng máy'));
  const html=labMarkup({rooms:[],showSuggestions:true,suggestions:[{asset_id:1,ambiguous:true,room_names:['A','B'],candidate:{switch_id:3,if_index:2}}]},{admin:true});
  assert.ok(html.includes('Nhiều phòng phù hợp'));
  assert.ok(!html.includes('data-action="lab-approve"'));
});

test('lab requests fence logout and changed-room responses',async()=>{
  global.document={getElementById:()=>({addEventListener(){}}),addEventListener(){}};
  const {state}=await import('../services/frontend/portal/state.js');
  const {loadLab,invalidateLab,labView}=await import('../services/frontend/portal/lab.js');
  const previous=global.fetch,pending=[];
  state.connected=true;state.username='isolated';state.role='admin';state.page='labs';
  global.fetch=()=>new Promise(resolve=>pending.push(resolve));
  const task=loadLab(()=>{});
  invalidateLab();state.connected=false;
  pending.forEach(resolve=>resolve(new Response(JSON.stringify({rooms:[{id:987654,name:'must disappear'}]}))));
  await task;
  assert.ok(!labView().includes('987654'));
  global.fetch=previous;
});

test('returning to the room list during a refresh still displays the saved room', async () => {
  global.document = {getElementById: () => ({addEventListener(){}}), addEventListener(){}};
  const {state} = await import('../services/frontend/portal/state.js');
  const {labAction, loadLab, invalidateLab, labView} = await import('../services/frontend/portal/lab.js');
  const room = {id:1, name:'Initial room', expected_count:30, assets:[]};
  const created = {id:2, name:'Newly saved room', expected_count:40, assets:[]};
  const response = data => new Response(JSON.stringify(data));
  const previous = global.fetch;
  state.connected = true;
  state.page = 'labs';
  state.username = 'room-list-test';
  invalidateLab();
  try {
    global.fetch = async url => response(url.includes('/rooms/1') ? room : {rooms:[room]});
    await labAction('lab-open', 1, () => {});
    let completeOldList;
    global.fetch = url => url.includes('/rooms/1') ? Promise.resolve(response(room)) :
      new Promise(resolve => { completeOldList = resolve; });
    const oldRefresh = loadLab(() => {});
    global.fetch = async () => response({rooms:[room, created]});
    await labAction('lab-close', '', () => {});
    completeOldList(response({rooms:[room]}));
    await oldRefresh;
    assert.match(labView(), /Newly saved room/);
  } finally {
    invalidateLab();
    state.connected = false;
    global.fetch = previous;
  }
});
