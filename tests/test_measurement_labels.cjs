const {test} = require('node:test');
const assert = require('node:assert/strict');

test('ICMP summary reports the sample and does not imply HTTPS loss', async () => {
  const {icmpSampleText} = await import('../services/frontend/portal/targets.mjs');
  const text=icmpSampleText({packets_sent:4,echo_replies:2,sample_complete:true});
  assert.match(text,/2\/4/);assert.match(text,/50/);assert.match(text,/ICMP/);assert.match(text,/Không suy ra.*TCP\/HTTPS/);
  assert.match(icmpSampleText({sample_complete:false}),/chưa hoàn tất/);
  assert.doesNotMatch(icmpSampleText({sample_complete:false}),/100%|0%/);
});

test('history labels HTTPS separately and names excluded timeout samples', async () => {
  const {state:s} = await import('../services/frontend/portal/state.js');
  const {historyView} = await import('../services/frontend/portal/network-views.js');
  Object.assign(s,{devices:[{id:1,name:'Web',service_type:'https'}],selected:'1',hours:24,historyLoading:false,historyError:'',metrics:[],checks:[
    {device_id:1,checked_at:new Date().toISOString(),ok:true,latency_ms:200},
    {device_id:1,checked_at:new Date().toISOString(),ok:false,latency_ms:null,error_code:'TIMEOUT'},
  ]});
  const html=historyView();
  assert.match(html,/Thời gian phản hồi HTTPS/);
  assert.match(html,/timeout/);
  assert.match(html,/không.*0 ms/);
});

test('ICMP history matches packet counts to each check timestamp', async () => {
  const {state:s} = await import('../services/frontend/portal/state.js');
  const {historyView} = await import('../services/frontend/portal/network-views.js');
  const at=new Date().toISOString();
  Object.assign(s,{devices:[{id:1,name:'Router',service_type:'icmp'}],selected:'1',hours:24,historyLoading:false,historyError:'',
    checks:[{device_id:1,checked_at:at,ok:true,latency_ms:2}],
    metrics:[{device_id:1,measured_at:at,name:'icmp_packets_sent',value:4},
             {device_id:1,measured_at:at,name:'icmp_echo_replies',value:2},
             {device_id:1,measured_at:at,name:'icmp_sample_complete',value:1}]});
  const html=historyView();
  assert.match(html,/RTT ping/);assert.match(html,/2\/4/);
});

test('a chart with only timeout samples still reports its sample population', async () => {
  const {latencyChart} = await import('../services/frontend/portal/chart.js');
  const html=latencyChart([{checked_at:new Date().toISOString(),latency_ms:null,ok:false,error_code:'TIMEOUT'}]);
  assert.match(html,/1 timeout/);assert.doesNotMatch(html,/<svg/);
});

test('median averages the two middle values for an even sample count', async () => {
  const {latencyChart} = await import('../services/frontend/portal/chart.js');
  const at=new Date().toISOString();
  const html=latencyChart([{checked_at:at,latency_ms:100,ok:true},{checked_at:at,latency_ms:300,ok:true}]);
  assert.match(html,/Trung vị<b class="num">200 ms/);
});
