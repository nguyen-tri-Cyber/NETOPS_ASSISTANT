const {test}=require('node:test');
const assert=require('node:assert/strict');

test('SNMP request errors expose controlled failure codes for troubleshooting',async()=>{
  const {request}=await import('../services/frontend/portal/state.js');
  const original=global.fetch;
  global.fetch=async()=>new Response(JSON.stringify({detail:{code:'SNMP_TIMEOUT',message:'Chưa lưu: kiểm tra SNMP không thành công.'}}),{status:502});
  try {await assert.rejects(request('/devices/1/snmp/config'),e=>e.code==='SNMP_TIMEOUT'&&/Chưa lưu/.test(e.message));}
  finally{global.fetch=original;}
});
