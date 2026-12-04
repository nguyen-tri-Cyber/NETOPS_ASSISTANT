// Read-only browser check against the running local product. Never creates targets.
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {spawn} = require('node:child_process');

const root = path.resolve(__dirname, '..');
const env = fs.readFileSync(path.join(root, '.env'), 'utf8');
const token = env.match(/^MONITOR_ADMIN_TOKEN\s*=\s*(.+)$/m)?.[1].trim().replace(/^['"]|['"]$/g, '');
if (!token) throw Error('Local admin token required for read-only browser verification');
const mobile = process.argv.includes('--mobile');
const checks = `<script type="module">
const wait = async predicate => { for(let i=0;i<500;i++){if(predicate())return;await new Promise(r=>setTimeout(r,20));}throw Error('UI timeout'); };
const check = (ok, message) => { if(!ok)throw Error(message); };
const select = (form, name, value) => {form.elements[name].value=value;form.elements[name].dispatchEvent(new Event('change',{bubbles:true}));};
try {
 const {state:s}=await import('/portal-assets/state.js');
 await wait(()=>s.loaded);s.refreshSeconds=0;
 const count=s.devices.length;
 check(document.querySelector('a[href="#infrastructure"]'),'Infrastructure navigation missing');
 check(document.querySelector('a[href="#services"]'),'Service navigation missing');
 check(document.querySelectorAll('.target-category-card').length===2,'Dashboard categories missing');
 const {categoryOf}=await import('/portal-assets/targets.mjs');
 const setGroup=async category=>{
   const select=document.getElementById('overview-category');
   check(select,'Overview category filter missing');
   select.value=category;select.dispatchEvent(new Event('change',{bubbles:true}));
   await wait(()=>s.overviewCategory===category && !s.overviewChecksLoading);
   const expected=s.devices.filter(d=>categoryOf(d)===category).map(d=>String(d.id));
   const options=[...document.querySelectorAll('#overview-device option')].map(o=>o.value).filter(Boolean);
   check(JSON.stringify(options)===JSON.stringify(expected),'Overview target leaked across categories');
   check(expected.length ? expected.includes(s.overviewDevice) : !s.overviewDevice && !s.overviewChecks.length,'Stale overview selection');
   if(!expected.length)check(document.getElementById('overview-device').disabled,'Empty overview select must be disabled');
 };
 await setGroup('infrastructure');await setGroup('services');
 check(document.getElementById('view').textContent.includes('timeout'),'Overview must disclose timeout samples');
 const selected=s.devices.find(d=>String(d.id)===s.overviewDevice);
 if(selected){
   location.hash='monitoring';await wait(()=>s.page==='monitoring' && document.getElementById('history-device'));
   const select=document.getElementById('history-device');select.value=String(selected.id);select.dispatchEvent(new Event('change',{bubbles:true}));
   await wait(()=>!s.historyLoading);
   const {latencyTitle}=await import('/portal-assets/overview-latency.mjs');
   check(document.getElementById('view').textContent.includes(latencyTitle(selected)),'History protocol label missing');
   check(document.getElementById('view').textContent.includes('timeout'),'History sample population missing');
   location.hash='overview';await wait(()=>s.page==='overview' && document.getElementById('overview-category'));
 }
 location.hash='infrastructure';await wait(()=>s.page==='infrastructure');
 check(s.targetCategory==='infrastructure','Wrong infrastructure scope');
 check(document.querySelectorAll('#device-kind option').length===7,'Infrastructure kinds missing');
 document.getElementById("add-device").click();
 let form=document.getElementById('device-form');
 check(form.elements.target_kind.value==='router','Wrong infrastructure default');
 check(form.elements.service_type.value==='icmp','Wrong infrastructure probe');
 check(form.elements.target_scope.value==='network','Wrong infrastructure permission');
 document.querySelector('#dialog [data-close-dialog]').click();
 location.hash='services';await wait(()=>s.page==='services');
 check(s.targetCategory==='services','Wrong service scope');
 check(document.querySelectorAll('#device-kind option').length===8,'Service kinds missing');
 document.getElementById("add-device").click();form=document.getElementById('device-form');
 check(form.elements.target_kind.value==='website' && form.elements.service_type.value==='https','Wrong website defaults');
 select(form,'target_kind','database');
 check(form.elements.port.required && !form.elements.port.value,'Database must require its actual port');
 form.elements.port.value='3306';
 check(document.getElementById('measurement-help').textContent.includes('chưa kiểm tra truy vấn'),'Missing database limitation');
 select(form,'target_kind','ssh');
 check(form.elements.port.value==='22' && form.elements.service_type.value==='tcp','Wrong SSH transport');
 select(form,'target_kind','database');
 check(form.elements.port.value==='3306','Custom database port was lost when switching kinds');
 select(form,'target_kind','api');select(form,'target_scope','network');
 check(form.elements.target_kind.value==='api','Internal API was misclassified by scope');
 document.querySelector('#dialog [data-close-dialog]').click();
 location.hash='ai';await wait(()=>s.page==='ai' && document.getElementById('target-category'));
 check(document.querySelector('.fleet-evidence h3').textContent.includes('Dịch vụ'),'AI scope not visible');
 const scope=document.getElementById('target-category');scope.value='infrastructure';scope.dispatchEvent(new Event('change',{bubbles:true}));
 await wait(()=>s.targetCategory==='infrastructure');
 check(!s.evidenceDevice && !s.incidentContext,'Stale AI target after scope change');
 check(s.devices.length===count,'Shared inventory was replaced');
 location.hash='services';await wait(()=>s.page==='services');
 check(document.documentElement.scrollWidth<=innerWidth+1,'Page overflows viewport');
 location.hash='overview';await wait(()=>s.page==='overview' && document.getElementById('overview-category'));
 await setGroup('services');
 check(document.documentElement.scrollWidth<=innerWidth+1,'Overview overflows viewport');
 document.getElementById('overview-category').scrollIntoView({block:'center'});
 document.body.dataset.browserCheck='passed';
} catch(error) { document.body.dataset.browserCheck='failed';document.body.dataset.browserError=error.message; }
</script>`;

const server = http.createServer((req,res) => {
  if(req.url.startsWith('/api/')) {
    if(!['GET','HEAD'].includes(req.method)){res.statusCode=405;res.end('Read-only verification');return;}
    const headers = {...req.headers, host:'127.0.0.1:8010', authorization:'Bearer '+token};
    const proxy = http.request({hostname:'127.0.0.1',port:8010,path:req.url,method:req.method,headers}, reply => {
      res.writeHead(reply.statusCode,reply.headers);reply.pipe(res);
    });
    proxy.on('error',()=>{res.statusCode=502;res.end();});req.pipe(proxy);return;
  }
  try {
    const file=req.url==='/'?'index.html':req.url.split('?')[0].replace('/portal-assets/','');
    const full=path.resolve(root,'services/frontend/portal',file);
    if(!full.startsWith(path.join(root,'services/frontend/portal')+path.sep))throw Error('Invalid asset');
    const data=fs.readFileSync(full);
    res.setHeader('Content-Type',file.endsWith('.html')?'text/html; charset=utf-8':file.endsWith('.css')?'text/css':'text/javascript; charset=utf-8');
    res.end(file==='index.html'?data.toString().replace('</body>',checks+'</body>'):data);
  } catch {res.statusCode=404;res.end();}
});
server.listen(0,'127.0.0.1',async()=>{
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'netops-target-ui-'));
  const screenshot=path.join(os.tmpdir(),mobile?'netops-targets-mobile.png':'netops-targets-desktop.png');
  const edge=process.env.NETOPS_BROWSER_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
  // Chromium's window minimum can clip a 390px CLI screenshot; set the actual viewport over CDP.
  const child=spawn(edge,['--headless','--disable-gpu','--no-first-run','--no-default-browser-check',
    '--user-data-dir='+profile,'--remote-debugging-port=0','about:blank']);
  const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  let socket;
  const timer=setTimeout(()=>child.kill(),45000);
  try {
    const active=path.join(profile,'DevToolsActivePort');
    for(let i=0;i<100 && !fs.existsSync(active);i++)await delay(100);
    const port=Number(fs.readFileSync(active,'utf8').split('\n')[0]);
    const pages=await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
    socket=new WebSocket(pages.find(page=>page.type==='page').webSocketDebuggerUrl);
    await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
    let id=0;const pending=new Map();
    socket.onmessage=event=>{
      const message=JSON.parse(event.data), task=pending.get(message.id);
      if(task){pending.delete(message.id);message.error?task.reject(Error(message.error.message)):task.resolve(message.result);}
    };
    const command=(method,params={})=>new Promise((resolve,reject)=>{
      const key=++id;pending.set(key,{resolve,reject});socket.send(JSON.stringify({id:key,method,params}));
    });
    await command('Emulation.setDeviceMetricsOverride',{width:mobile?390:1440,height:mobile?844:1100,deviceScaleFactor:1,mobile});
    await command('Page.navigate',{url:'http://127.0.0.1:'+server.address().port+'/'});
    let result;
    for(let i=0;i<300;i++){
      result=await command('Runtime.evaluate',{expression:'JSON.stringify({status:document.body?.dataset.browserCheck,error:document.body?.dataset.browserError,width:innerWidth})',returnByValue:true});
      const value=JSON.parse(result.result.value);
      if(value.status){result=value;break;}
      await delay(100);
    }
    const capture=await command('Page.captureScreenshot',{format:'png'});
    fs.writeFileSync(screenshot,Buffer.from(capture.data,'base64'));
    if(result?.status!=='passed')throw Error(result?.error || 'No browser result');
    if(result.width!==(mobile?390:1440))throw Error('Incorrect browser viewport');
    console.log('Browser passed: real inventory, both workspaces, forms, permission boundary, AI scope; viewport '+result.width+'px.');
    console.log('Screenshot: '+screenshot);
  } catch(error){console.error(error.message);process.exitCode=1;}
  finally {clearTimeout(timer);socket?.close();child.kill();server.close();}
});
