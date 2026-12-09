import {state as s,request,canAdmin} from './state.js';
import {discoveryMarkup,inventoryMarkup,historyMarkup} from './discovery-view.mjs';
import {scopeDialog,importDialog,enrollmentDialog} from './discovery-dialogs.js';
import {openDialog} from './dialogs.js';
import {assignInventoryAssets} from './lab.js';
import {bindingRetirementDialog,identityDialog} from './lab-dialogs.js';

let version=0;
const blank=()=>({scopes:[],jobs:[],assets:[],selected:new Set(),loading:false,error:'',scopeId:'',search:'',assetsNext:null,jobsNext:null});
let d=blank(),history=null;
export function invalidateDiscovery(){version++;d=blank();history=null;}
export const discoveryView=()=>discoveryMarkup(d,{admin:canAdmin()});
export const inventoryView=()=>inventoryMarkup(d,{admin:canAdmin()});
export async function loadDiscovery(render,older=false,jobsOlder=false){
  if(!s.connected)return;
  const ticket=++version,username=s.username;
  d.loading=true;d.error='';render();
  try{
    const query=`?limit=50${d.scopeId?'&scope_id='+d.scopeId:''}${d.search?'&search='+encodeURIComponent(d.search):''}${older&&d.assetsNext?'&before_id='+d.assetsNext:''}`;
    const [scopes,jobs,assets]=await Promise.all([request('/discovery/scopes'),request('/discovery/jobs?limit=30'+(jobsOlder&&d.jobsNext?'&before_id='+d.jobsNext:'')),request('/inventory'+query)]);
    if(ticket!==version||!s.connected||s.username!==username)return;
    d.scopes=scopes.scopes;d.jobs=jobsOlder?[...d.jobs,...jobs.jobs].slice(-500):jobs.jobs;d.jobsNext=jobs.next_before_id;
    d.assets=older?[...d.assets,...assets.assets].slice(-1000):assets.assets;d.assetsNext=assets.next_before_id;
    const ids=new Set(d.assets.map(a=>a.id));d.selected=new Set([...d.selected].filter(id=>ids.has(id)));
  }catch(error){if(ticket===version)d.error=error.message;}
  finally{if(ticket===version){d.loading=false;render();}}
}
export async function discoveryAction(name,id,render){
  const saved=async()=>{d.selected.clear();await loadDiscovery(render);};
  if(name==='discovery-config')return scopeDialog(d.scopes.find(x=>x.id===Number(id)),saved);
  if(name==='discovery-import')return importDialog(d.scopes.find(x=>x.id===Number(id)),saved);
  if(name==='discovery-enroll')return enrollmentDialog(d.assets.filter(a=>d.selected.has(a.id)&&!a.monitoring_device_id&&!a.binding_ended_at),saved);
  if(name==='discovery-assign-room')return assignInventoryAssets(d.assets.filter(a=>d.selected.has(a.id)),saved);
  if(name==='discovery-identity'){const asset=d.assets.find(a=>a.id===Number(id));if(asset)identityDialog(asset,saved);return;}
  if(name==='discovery-retire-binding')return bindingRetirementDialog(d.assets.find(a=>a.id===Number(id)),saved);
  if(name==='discovery-select'){
    const n=Number(id);if(d.selected.has(n))d.selected.delete(n);else if(d.selected.size<100)d.selected.add(n);
    render();return;
  }
  if(name==='discovery-filter'){d.scopeId=id;d.search='';d.selected.clear();location.hash='inventory';return loadDiscovery(render);}
  if(name==='discovery-search'){d.search=document.getElementById('inventory-search')?.value.trim()||'';d.scopeId=document.getElementById('inventory-scope')?.value||'';d.selected.clear();}
  if(name==='discovery-clear'){d.scopeId='';d.search='';d.selected.clear();}
  if(name==='discovery-detail'||name==='discovery-detail-older'){
    const ticket=version,username=s.username;
    const result=await request(`/inventory/${Number(id)}?limit=30`+(name.endsWith('older')&&history?.next_before_id?'&before_id='+history.next_before_id:''));
    if(ticket!==version||!s.connected||s.username!==username)return;
    history=name.endsWith('older')?{...result,observations:[...history.observations,...result.observations].slice(-500)}:result;
    openDialog('Lịch sử nhận diện / thay đổi IP',historyMarkup(history));return;
  }
  if(name==='discovery-scan'){
    if(!canAdmin())return;
    await request(`/discovery/scopes/${Number(id)}/jobs`,{method:'POST'});
  }
  return loadDiscovery(render,name==='discovery-older',name==='discovery-jobs-older');
}

document.addEventListener('change',event=>{
  if(event.target.id==='inventory-scope'){
    d.scopeId=event.target.value;d.selected.clear();
    document.querySelector('[data-action="discovery-search"]')?.click();
  }
});
document.addEventListener('keydown',event=>{
  if(event.target.id==='inventory-search'&&event.key==='Enter'){
    event.preventDefault();document.querySelector('[data-action="discovery-search"]')?.click();
  }
});
