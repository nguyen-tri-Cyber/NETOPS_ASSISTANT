const {test}=require('node:test');
const assert=require('node:assert/strict');
const load=()=>import('../services/frontend/portal/snmp-view.mjs');
const device={id:1,name:'Switch <test>',host:'127.0.0.1'};

test('SNMP shows missing and failure states without inventing port data',async()=>{
  const {snmpMarkup}=await load();
  const blank=snmpMarkup(device,{configured:false,snapshots:[]});
  assert.match(blank,/Chưa cấu hình SNMP/);
  assert.match(blank,/Chưa đủ dữ liệu băng thông/);
  assert.doesNotMatch(blank,/snmp-config/);
  assert.match(snmpMarkup(device,null,{admin:true}),/snmp-config/);
  const failed=snmpMarkup(device,{configured:true,enabled:true,snapshots:[{ok:false,error_code:'SNMP_TIMEOUT',measured_at:new Date().toISOString(),data:{}}]});
  assert.match(failed,/SNMP_TIMEOUT/);
  assert.match(failed,/độc lập với ICMP/);
  assert.match(failed,/Switch &lt;test&gt;/);
});

test('SNMP renders supplied counters, logical port map, MAC and measured rates',async()=>{
  const {snmpMarkup}=await load();
  const html=snmpMarkup(device,{configured:true,enabled:true,interval_seconds:60,watched_interfaces:[1],snapshots:[{
    ok:true,measured_at:new Date().toISOString(),data:{system:{name:'SW',model:null},
    interfaces:[{if_index:1,name:'Gi1',admin_status:1,oper_status:1,in_bps:800,out_bps:400}],
    macs:[{mac:'00:11:22:33:44:55',if_index:1,bridge_port:1,vlans:[20]}]}}]});
  assert.match(html,/Sơ đồ logic/);
  assert.match(html,/00:11:22:33:44:55/);
  assert.match(html,/800/);
  assert.match(html,/Không có dữ liệu/);
  assert.match(html,/data-action="snmp-port"/);
});

test('bandwidth chart breaks paths at missing snapshots',async()=>{
  const {bandwidthChart}=await load();
  const rows=[0,1,2].map(i=>({ok:i!==1,measured_at:new Date(1700000000000+i*60000).toISOString(),data:{interfaces:[{if_index:1,in_bps:10,out_bps:null}]}}));
  const html=bandwidthChart(rows.reverse(),1);
  assert.equal((html.match(/<polyline/g)||[]).length,2);
  assert.doesNotMatch(html,/NaN|undefined/);
});

test('a previous configuration snapshot is never shown as current port state',async()=>{
  const {snmpMarkup}=await load();
  const html=snmpMarkup(device,{configured:true,enabled:true,snapshots:[{
    current_configuration:false,ok:true,measured_at:new Date().toISOString(),
    data:{interfaces:[{if_index:1,name:'old-port',oper_status:1}],macs:[]}}]});
  assert.match(html,/Chưa có phép đo cho cấu hình\/IP hiện tại/);
  assert.doesNotMatch(html,/old-port/);
});
