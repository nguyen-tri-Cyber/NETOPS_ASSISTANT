const {test}=require('node:test');
const assert=require('node:assert/strict');

test('approval view escapes untrusted proposals and shows exact review data',async()=>{
  const {approvalsPanel}=await import('../services/frontend/portal/approval-view.mjs');
  const html=approvalsPanel([{id:'proposal-id',action:'device.delete',label:'Xóa mục tiêu',status:'pending',
    expires_at:'2999-01-01T00:00:00Z',created_at:'2026-12-04T00:00:00Z',
    reason:'<img src=x onerror=alert(1)>',snapshot:{host:'old.internal'},parameters:{name:'<script>'}}]);
  assert.ok(!html.includes('<img')&&!html.includes('<script>'));
  assert.ok(html.includes('old.internal')&&html.includes('agent-approve')&&html.includes('agent-reject'));
});

test('expired and processed proposals cannot be approved from the rendered view',async()=>{
  const {approvalsPanel}=await import('../services/frontend/portal/approval-view.mjs');
  for(const status of ['succeeded','failed','expired','rejected','stale','executing']){
    const html=approvalsPanel([{id:'x',label:'Test',status,parameters:{},snapshot:{},expires_at:'2999-01-01T00:00:00Z'}]);
    assert.ok(!html.includes('data-action="agent-approve"'));
  }
  assert.ok(!approvalsPanel([{id:'x',status:'pending',parameters:{},snapshot:{},expires_at:'2000-01-01T00:00:00Z'}]).includes('data-action="agent-approve"'));
  assert.ok(approvalsPanel().includes('Chưa có đề xuất AI'));
});

test('review explains changed fields and preserves full configuration for inspection',async()=>{
  const {approvalReview}=await import('../services/frontend/portal/approval-view.mjs');
  const html=approvalReview({action:'device.update',snapshot:{name:'Website',interval_seconds:60,enabled:true},
    parameters:{name:'Website',interval_seconds:120,enabled:true}});
  assert.ok(html.includes('Chu kỳ kiểm tra')&&html.includes('60 giây')&&html.includes('120 giây'));
  assert.ok(html.includes('Trước thay đổi')&&html.includes('Sau thay đổi'));
  assert.ok(html.includes('Dữ liệu kỹ thuật')&&html.includes('interval_seconds'));
});

test('pending proposals are prioritized and locally expired ones are labeled expired',async()=>{
  const {approvalsPanel}=await import('../services/frontend/portal/approval-view.mjs');
  const html=approvalsPanel([
    {id:'old',label:'Processed target',status:'succeeded'},
    {id:'expired',label:'Expired target',status:'pending',expires_at:'2000-01-01T00:00:00Z'},
    {id:'new',label:'Pending target',status:'pending',expires_at:'2999-01-01T00:00:00Z'}]);
  assert.ok(html.indexOf('Pending target')<html.indexOf('Processed target'));
  assert.match(html,/approval-status expired[^>]*>Hết hạn/);
});
