// Real headless Edge + disposable local FastAPI/SQLite; no production requests or writes.
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {spawn}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const port=18014,base='http://127.0.0.1:'+port;
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const profile=fs.mkdtempSync(path.join(os.tmpdir(),'netops-lab-edge-'));
const screenshots=process.env.NETOPS_BROWSER_REPORT_DIR||path.join(root,'backups','lab-browser');
fs.mkdirSync(screenshots,{recursive:true});
const app=spawn(path.join(root,'.venv','Scripts','python.exe'),['-m','uvicorn','tests.lab_browser_app:app','--host','127.0.0.1','--port',String(port)],{cwd:root,stdio:['ignore','pipe','pipe'],windowsHide:true});
let logs='';app.stdout.on('data',b=>logs+=b);app.stderr.on('data',b=>logs+=b);
let edge,socket,seq=0;const pending=new Map(),errors=[];let report=[];
const command=(method,params={})=>new Promise((resolve,reject)=>{const id=++seq;const timer=setTimeout(()=>{pending.delete(id);reject(Error('CDP timeout: '+method));},10000);pending.set(id,{resolve:value=>{clearTimeout(timer);resolve(value);},reject:error=>{clearTimeout(timer);reject(error);}});socket.send(JSON.stringify({id,method,params}));});
const evaluate=async expression=>{const r=await command('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value;};
const wait=async(expression,label)=>{for(let i=0;i<150;i++){if(await evaluate(expression))return;await delay(100);}throw Error('Timeout: '+label);};
const click=selector=>evaluate(`(()=>{const n=document.querySelector(${JSON.stringify(selector)});if(!n)throw Error('Missing '+${JSON.stringify(selector)});n.click();})()`);
const fill=(id,values)=>evaluate(`(()=>{const f=document.getElementById(${JSON.stringify(id)});for(const [key,value] of Object.entries(${JSON.stringify(values)})){const n=f.elements.namedItem(key);if(n.type==='checkbox')n.checked=value;else n.value=value;}})()`);
const submit=id=>evaluate(`document.getElementById(${JSON.stringify(id)}).requestSubmit()`);
const screenshot=async name=>{const r=await command('Page.captureScreenshot',{format:'png'});fs.writeFileSync(path.join(screenshots,name+'.png'),Buffer.from(r.data,'base64'));};
async function main(){
  for(let i=0;i<100;i++){try{if((await fetch(base+'/health')).ok)break;}catch{}await delay(100);}
  if(app.exitCode!==null)throw Error(logs);
  edge=spawn(process.env.NETOPS_BROWSER_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',[
    '--headless','--disable-gpu','--no-first-run','--no-default-browser-check','--user-data-dir='+profile,'--remote-debugging-port=0','about:blank'],{windowsHide:true});
  const active=path.join(profile,'DevToolsActivePort');
  for(let i=0;i<100&&!fs.existsSync(active);i++)await delay(100);
  const debug=Number(fs.readFileSync(active,'utf8').split('\n')[0]);
  const pages=await(await fetch('http://127.0.0.1:'+debug+'/json/list')).json();
  socket=new WebSocket(pages.find(p=>p.type==='page').webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{socket.onopen=resolve;socket.onerror=reject;});
  socket.onmessage=event=>{
    const m=JSON.parse(event.data),task=pending.get(m.id);
    if(task){pending.delete(m.id);m.error?task.reject(Error(m.error.message)):task.resolve(m.result);}
    if(m.method==='Runtime.exceptionThrown')errors.push(m.params.exceptionDetails.exception?.description||m.params.exceptionDetails.text);
    if(m.method==='Log.entryAdded'&&/Content Security Policy/i.test(m.params.entry.text))errors.push(m.params.entry.text);
  };
  await command('Runtime.enable');
  await command('Log.enable');
  await command('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  await command('Page.navigate',{url:base+'/#labs'});
  await wait("!!document.getElementById('login-form')?.onsubmit",'login module ready');
  await fill('login-form',{username:'lab-browser-admin',password:'Isolated-browser-only-2026'});await submit('login-form');
  await wait("document.querySelectorAll('.lab-room-card').length===2",'room overview');
  const navigation = await evaluate(`Array.from(
    document.querySelectorAll('#navigation .nav-group'),
    group => Array.from(group.querySelectorAll('a'), link => link.hash)
  )`);
  const expectedNavigation = [
    ['#overview', '#infrastructure', '#services', '#monitoring'],
    ['#discovery', '#inventory', '#labs'],
    ['#incidents', '#notifications', '#ai'],
    ['#reports', '#settings'],
  ];
  if (JSON.stringify(navigation) !== JSON.stringify(expectedNavigation)) {
    throw Error('Unexpected navigation groups or link order');
  }
  if (!await evaluate("document.getElementById('add-device').hidden && !!document.querySelector('[data-action=lab-create].primary')")) {
    throw Error('The room overview does not show its contextual primary action');
  }
  console.log('Browser: logged in and loaded overview');
  report.push('admin cookie login, grouped navigation and room overview');
  await click('#navigation a[href="#overview"]');
  await wait("document.querySelector('.health-title')?.textContent.includes('1 mục tiêu quá hạn phép đo')",
    'overview flags an overdue measurement');
  if (!await evaluate("!document.getElementById('add-device').hidden && document.querySelector('#navigation [aria-current=page]').hash==='#overview'")) {
    throw Error('Overview navigation or add-target action is incorrect');
  }
  await click('#navigation a[href="#labs"]');
  await wait("document.querySelectorAll('.lab-room-card').length===2", 'return to labs');
  report.push('overview reports the overdue target even while the API responds');
  await click('[data-action="lab-open"][data-id="1"]');
  await wait("document.querySelectorAll('.lab-computer').length===6",'computer grid');
  for(const state of ['responsive','no_response','unknown','stale','unmonitored','identity_review']){
    if(!await evaluate(`!!document.querySelector('.lab-computer.lab-${state}')`))throw Error('Missing state '+state);
  }
  await click('[data-action="lab-detail"][data-id="1"]');
  await wait("document.getElementById('dialog').open",'asset detail');
  if(!await evaluate("document.getElementById('dialog').textContent.includes('127.0.0.1')"))throw Error('Missing asset IP');
  await click('[data-close-dialog]');
  await click('[data-action="lab-edit"]');
  await fill('lab-room-form',{location:'Đã sửa bằng trình duyệt',expected_count:42});await submit('lab-room-form');
  await wait("!document.getElementById('dialog').open && document.querySelector('.lab-room-location')?.textContent.includes('42')",'edit room');
  report.push('six states, real detail dialog, room edit persisted');
  console.log('Browser: grid, detail and edit passed');
  await click('[data-action="lab-suggestions"]');
  await wait("!!document.querySelector('[data-action=\"lab-approve\"]')",'suggestion');
  await click('[data-action="lab-approve"]');
  await fill('lab-suggestion-form',{confirmed:true});await submit('lab-suggestion-form');
  await wait("!document.getElementById('dialog').open && document.querySelectorAll('.lab-computer').length===7",'confirm suggestion');
  report.push('suggestion reviewed and assigned through real API');
  await click('[data-action="lab-identity"][data-id="6"]');
  await fill('lab-identity-form',{confirmed:true});await submit('lab-identity-form');
  await wait("!document.getElementById('dialog').open && !document.querySelector('.lab-computer.lab-identity_review')",'identity confirmation');
  report.push('identity confirmation resets to unknown');
  await click('[data-action="lab-select"][data-id="1"]');await click('[data-action="lab-select"][data-id="2"]');
  await click('[data-action="lab-unassign"]');await fill('lab-unassign-form',{confirmed:true});await submit('lab-unassign-form');
  await wait("!document.getElementById('dialog').open && document.querySelectorAll('.lab-computer').length===5",'bulk unassign');
  await click('[data-action="lab-assign"]');
  await wait("document.querySelectorAll('.lab-picker-row').length===7",'inventory picker');
  await click('.lab-picker-row input[value="1"]');await click('.lab-picker-row input[value="2"]');await click('#lab-picker-next');
  await wait("!!document.getElementById('lab-assignment-form')",'assignment dialog');
  await fill('lab-assignment-form',{confirmed:true});await submit('lab-assignment-form');
  await wait("!document.getElementById('dialog').open && document.querySelectorAll('.lab-computer').length===7",'bulk assign');
  report.push('bulk unassign + inventory picker + bulk assign');
  await click('[data-action="lab-close"]');
  await wait("document.querySelectorAll('.lab-room-card').length===2",'return to room list');
  await click('[data-action="lab-create"]');await fill('lab-room-form',{name:'Phòng tạo qua trình duyệt',location:'Kiểm thử cách ly',expected_count:24});await submit('lab-room-form');
  await wait("!document.getElementById('dialog').open && document.querySelectorAll('.lab-room-card').length===3",'created room overview');
  await screenshot('overview-desktop');
  await click('[data-action="lab-open"][data-id="1"]');
  await wait("document.querySelectorAll('.lab-computer').length===7",'grid for layouts');
  for(const width of [320,390,768,1440])for(const theme of ['light','dark']){
    await command('Emulation.setDeviceMetricsOverride',{width,height:width<500?900:1100,deviceScaleFactor:1,mobile:width<500});
    await evaluate(`document.documentElement.dataset.theme=${JSON.stringify(theme)}`);await delay(100);
    const dims=await evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})');
    if(dims.scroll>width+1){console.error(await evaluate("JSON.stringify([...document.querySelectorAll('body *')].map(n=>({tag:n.tagName,cls:n.className,width:n.getBoundingClientRect().width,right:n.getBoundingClientRect().right})).filter(n=>n.right>innerWidth+1).slice(-25))"));throw Error('Overflow '+width+' '+theme+': '+dims.scroll);}
    await screenshot('grid-'+width+'-'+theme);
  }
  report.push('320/390/768/1440px light and dark without page overflow');
  await command('Emulation.setDeviceMetricsOverride',{width:1440,height:1100,deviceScaleFactor:1,mobile:false});
  await evaluate("location.hash='inventory'");
  await wait("!!document.querySelector('[data-action=\"discovery-select\"][data-id=\"1\"]')",'inventory selection');
  await click('[data-action="discovery-select"][data-id="1"]');await click('[data-action="discovery-select"][data-id="2"]');
  await click('[data-action="discovery-assign-room"]');
  await wait("!!document.getElementById('lab-assignment-form')",'assign from inventory');
  await fill('lab-assignment-form',{room_id:2,replace_existing:true,confirmed:true});await submit('lab-assignment-form');
  await wait("!document.getElementById('dialog').open",'inventory transfer');
  const retireButton = '[data-action="discovery-retire-binding"][data-id="4"]';
  await wait(`!!document.querySelector(${JSON.stringify(retireButton)})`, 'expired IP–MAC binding');
  await click(retireButton);
  await fill('binding-retirement-form',{confirmed:true,reason:'Đã đối chiếu DHCP trong bộ kiểm thử'});
  await submit('binding-retirement-form');
  await wait("!document.getElementById('dialog').open && document.body.textContent.includes('Đã kết thúc liên kết IP–MAC')",
    'saved binding retirement');
  report.push('admin retires an expired binding through Inventory and sees the retained record');
  await evaluate("location.hash='labs'");
  await wait("document.querySelectorAll('.lab-computer').length===5",'transferred room membership');
  report.push('direct Inventory selection + explicit bulk transfer to another room');
  await click('#connect-button');await wait("!document.getElementById('login-screen').hidden",'logout');
  await fill('login-form',{username:'lab-browser-viewer',password:'Isolated-browser-only-2026'});await submit('login-form');
  await wait("document.querySelectorAll('.lab-room-card').length===3",'viewer login');
  if(await evaluate("!!document.querySelector('[data-action=\"lab-create\"]')"))throw Error('Viewer sees admin controls');
  await click('[data-action="lab-open"][data-id="1"]');await wait("document.querySelectorAll('.lab-computer').length===5",'viewer grid');
  if(await evaluate("!!document.querySelector('[data-action=\"lab-edit\"],[data-action=\"lab-unassign\"],[data-action=\"lab-assign\"]')"))throw Error('Viewer sees mutation controls');
  report.push('viewer reads grid without management controls');
  await command('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 1, mobile: false});
  await click('#menu-toggle');
  await wait("!document.getElementById('sidebar').inert && document.getElementById('sidebar').getBoundingClientRect().left >= -1 && document.getElementById('menu-toggle').getAttribute('aria-expanded')==='true'", 'mobile menu open');
  await screenshot('navigation-mobile');
  await click('#navigation a[href="#overview"]');
  await wait("document.querySelector('#navigation [aria-current=page]')?.hash==='#overview' && document.getElementById('sidebar').inert", 'mobile menu closes after navigation');
  report.push('mobile navigation opens, follows the selected link and closes');
  if(errors.length)throw Error(errors.join('\n'));
  const result={passed:true,checks:report,browser_exceptions:errors,fixture:'isolated SQLite with synthetic evidence, real FastAPI and cookies',production_writes:false,screenshots};
  fs.writeFileSync(path.join(screenshots,'report.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));
}
main().catch(async error=>{try{if(socket)await screenshot('failure');}catch{}console.error(error.stack);console.error(logs.slice(-3000));process.exitCode=1;}).finally(()=>{socket?.close();edge?.kill();app.kill();});
