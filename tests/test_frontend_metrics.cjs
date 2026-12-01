const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const context = vm.createContext({});
for (const file of ['chat_view.js', 'telemetry.js']) {
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../services/frontend/static/js', file), 'utf8'), context);
}

test('model text and network output cannot inject HTML', () => {
  assert.equal(context.parseMarkdownClean('<img src=x onerror=alert(1)>'), '&lt;img src=x onerror=alert(1)&gt;');
  const rendered = context.formatToolResultMetric({name:'dns_lookup', ok:true, simulated:false,
    data:{host:'<img src=x>', addresses:['127.0.0.1']}});
  assert.match(rendered.metricStr, /THẬT/);
  assert.doesNotMatch(rendered.metricStr, /<img/);
  assert.match(rendered.metricStr, /127.0.0.1/);
});

test('no fabricated default measurements before tools run', () => {
  const html = context.renderOverviewPanel('test');
  assert.doesNotMatch(html, /12\.4 ms|192\.0\.2\.10|Closed \/ Refused/);
  assert.match(html, /Chưa có dữ liệu/);
  assert.match(context.renderTelemetryPanel('test'), /MINH HỌA/);
});
