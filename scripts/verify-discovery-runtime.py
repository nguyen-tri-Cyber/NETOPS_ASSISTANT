"""Read-only deployed verification. Secrets stay inside the existing API container."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
FILES=['services/monitoring/discovery_service.py','services/monitoring/discovery_api.py',
       'services/monitoring/discovery_worker.py','services/monitoring/discovery_collector.py',
       'services/monitoring/discovery_ai.py','services/monitoring/snmp_collector.py',
       'services/frontend/portal/discovery.js','services/frontend/portal/discovery-dialogs.js',
       'services/frontend/portal/discovery-view.mjs','services/frontend/portal/discovery.css',
       'services/frontend/portal/app.js','services/frontend/portal/state.js']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['before','after'])
    args=parser.parse_args()
    baseline=ROOT/'backups'/'discovery-runtime-before.json'
    previous=json.loads(baseline.read_text()) if args.phase=='after' else {}
    code=r'''
import os,json,hashlib,asyncio
from pathlib import Path
import httpx
from sqlalchemy import create_engine,text
engine=create_engine(os.environ['MONITOR_DATABASE_URL'])
def digest(rows):return hashlib.sha256(json.dumps(rows,sort_keys=True,default=str).encode()).hexdigest()
with engine.connect() as db:
    max_check=PREVIOUS.get('check_cutoff') or db.execute(text('SELECT coalesce(max(id),0) FROM check_results')).scalar()
    checks=[dict(r) for r in db.execute(text('SELECT * FROM check_results WHERE id<=:maximum ORDER BY id'),{'maximum':max_check}).mappings()]
    config=[dict(r) for r in db.execute(text('SELECT id,name,host,service_type,target_category,target_kind,target_scope,port,path,interval_seconds,timeout_seconds,enabled,authorized FROM devices ORDER BY id')).mappings()]
    report={'schema':db.execute(text('SELECT version_num FROM alembic_version')).scalar(),
        'device_count':len(config),'device_configuration_sha256':digest(config),'check_cutoff':max_check,
        'old_checks_count':len(checks),'old_checks_sha256':digest(checks),
        'users':db.execute(text('SELECT count(*) FROM api_users')).scalar(),
        'incidents':db.execute(text('SELECT count(*) FROM incidents')).scalar()}
    if PHASE=='after':
        report['discovery_counts']={t:db.execute(text('SELECT count(*) FROM '+t)).scalar() for t in
            ['discovery_scopes','discovery_jobs','inventory_assets','discovery_observations']}
if PHASE=='after':
    assert report['schema']=='0009_discovery'
    for field in ['device_count','device_configuration_sha256','old_checks_count','old_checks_sha256','users']:
        assert report[field]==PREVIOUS[field],field
    assert all(value==0 for value in report['discovery_counts'].values())
    headers={'Authorization':'Bearer '+os.environ['MONITOR_ADMIN_TOKEN']}
    with httpx.Client(base_url='http://127.0.0.1:8010',headers=headers,trust_env=False,timeout=10) as client:
        report['health']=client.get('/health').json()
        report['http']={path:client.get(path).status_code for path in ['/api/v2/discovery/scopes','/api/v2/discovery/jobs','/api/v2/inventory']}
        assert all(status==200 for status in report['http'].values())
        assert client.get('/api/v2/inventory').json()['assets']==[]
        report['unauthenticated_status']=httpx.get('http://127.0.0.1:8010/api/v2/inventory',trust_env=False).status_code
        assert report['unauthenticated_status']==401
        report['hashes']={path:hashlib.sha256(Path('/app',path).read_bytes()).hexdigest() for path in FILES}
        for path in FILES:
            if '/portal/' in path:
                response=client.get('/portal-assets/'+path.split('/portal/')[1]);response.raise_for_status()
                assert hashlib.sha256(response.content).hexdigest()==report['hashes'][path]
    async def mcp():
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        results={}
        admin=Path(os.environ['AGENT_PROPOSAL_TOKEN_FILE']).read_text().strip()
        if not admin.startswith('Bearer '):admin='Bearer '+admin
        monitor='Bearer '+os.environ['MONITOR_MCP_TOKEN'] if os.getenv('MONITOR_MCP_TOKEN') else None
        # API intentionally does not hold the agent's monitor MCP token. Admin endpoint uses its mounted file.
        entries=[('chatgpt-mcp',admin)]
        if monitor:entries.append(('monitor-mcp',monitor))
        for service,authorization in entries:
            async with httpx.AsyncClient(headers={'Authorization':authorization},trust_env=False,timeout=10) as client:
                async with streamable_http_client('http://'+service+':8011/mcp',http_client=client) as streams:
                    async with ClientSession(streams[0],streams[1]) as session:
                        await session.initialize()
                        response=await session.call_tool('get_discovery',{'limit':2})
                        assert not response.is_error
                        assert response.structured_content['assets']==[]
                        results[service]={'get_discovery':'passed','assets':0}
        return results
    report['mcp']=asyncio.run(mcp())
print(json.dumps(report))
'''
    script='PHASE='+repr(args.phase)+'\nPREVIOUS='+repr(previous)+'\nFILES='+repr(FILES)+'\n'+code
    result=subprocess.run(['docker','exec','-i','netops-product-monitor-api-1','python','-c',script],
        check=True,capture_output=True,text=True,cwd=ROOT)
    report=json.loads(result.stdout.strip().splitlines()[-1])
    if args.phase=='after':
        monitor_code=r'''
import asyncio,os,json,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def main():
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+os.environ['MONITOR_MCP_TOKEN']},trust_env=False,timeout=10) as client:
        async with streamable_http_client('http://monitor-mcp:8011/mcp',http_client=client) as streams:
            async with ClientSession(streams[0],streams[1]) as session:
                await session.initialize()
                response=await session.call_tool('get_discovery',{'limit':2})
                assert not response.is_error and response.structured_content['assets']==[]
                print(json.dumps({'get_discovery':'passed','assets':0}))
asyncio.run(main())
'''
        monitor=subprocess.run(['docker','exec','netops-product-monitor-mcp-1','python','-c',monitor_code],
            check=True,capture_output=True,text=True,cwd=ROOT)
        report['mcp']['monitor-mcp']=json.loads(monitor.stdout.strip().splitlines()[-1])
        for file in FILES:
            assert hashlib.sha256((ROOT/file).read_bytes()).hexdigest()==report['hashes'][file],file
    target=baseline if args.phase=='before' else ROOT/'backups'/'discovery-runtime-after.json'
    target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':main()
