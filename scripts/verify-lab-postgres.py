"""Use existing containers and a UUID-owned disposable PostgreSQL database only."""
import io
import json
from pathlib import Path
import subprocess
import tarfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
DB_CONTAINER = 'netops-product-monitor-db-1'
API_CONTAINER = 'netops-product-monitor-api-1'

VERIFY = r'''
import asyncio, os, json, threading
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import create_engine, select, text, func
from sqlalchemy.engine import make_url
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from services.monitoring.db import make_session_factory
from services.monitoring.models import Device, InventoryAsset, DiscoveryScope, LabMembership, CheckResult, utcnow
from services.monitoring.discovery_service import save_observations, lock_discovery
from services.monitoring.repository import save_check
from services.monitoring.probe import ProbeResult
from services.monitoring.worker import claim_due, check_one
from services.monitoring.main import create_app

assert DATABASE.startswith('netops_lab_verify_') and len(DATABASE)==50
os.environ['MONITOR_DATABASE_URL']=make_url(os.environ['MONITOR_DATABASE_URL']).set(database=DATABASE).render_as_string(hide_password=False)
os.environ['MONITOR_ADMIN_TOKEN']='isolated-postgres-lab-test'
os.environ['MONITOR_RATE_LIMIT_PER_MINUTE']='10000'
os.environ['ALLOWED_NETWORKS']='127.0.0.0/24'
engine=create_engine(os.environ['MONITOR_DATABASE_URL'])
cfg=Config('alembic.ini')
command.upgrade(cfg,'0009_discovery')
# Reconstruct real 0009 because the initial migration imports current metadata.
with engine.begin() as db:
    for table in ('lab_memberships','lab_rooms'):
        db.execute(text('DROP TABLE '+table))
    for column in ('identity_changed_at','identity_blocked','identity_revision'):
        db.execute(text('ALTER TABLE devices DROP COLUMN '+column))
    for column in ('target_host','identity_revision'):
        db.execute(text('ALTER TABLE check_results DROP COLUMN '+column))
    db.execute(text("INSERT INTO devices(name,host,service_type,target_category,target_kind,target_scope,path,interval_seconds,timeout_seconds,enabled,authorized,status,created_at) VALUES('legacy-preserved','127.0.0.50','icmp','infrastructure','network_device','network','/',60,2,true,false,'online',CURRENT_TIMESTAMP)"))
    db.execute(text("INSERT INTO check_results(device_id,checked_at,ok) SELECT id,CURRENT_TIMESTAMP,true FROM devices WHERE name='legacy-preserved'"))
command.upgrade(cfg,'head')
with engine.connect() as db:
    assert db.execute(text('SELECT count(*) FROM devices')).scalar()==1
    assert db.execute(text('SELECT count(*) FROM check_results')).scalar()==1
    assert db.execute(text('SELECT identity_revision FROM devices')).scalar()==1
sessions=make_session_factory(engine)
with sessions() as db:
    scope=DiscoveryScope(name='isolated',cidr='127.0.0.0/24',enabled=False,settings={})
    db.add(scope);db.flush();sid=scope.id
    save_observations(db,scope,[{'ip':'127.0.0.1','mac':'00:11:22:33:44:55','source':'host.arp'}],utcnow())
    asset=db.scalar(select(InventoryAsset))
    device=Device(name='identity-test',host='127.0.0.1',service_type='icmp',authorized=True)
    db.add(device);db.flush();did=device.id;aid=asset.id
    asset.monitoring_device_id=did
    db.commit()
api=TestClient(create_app(engine))
headers={'Authorization':'Bearer isolated-postgres-lab-test'}
rid=api.post('/api/v2/lab/rooms',json={'name':'Isolated lab','expected_count':40},headers=headers).json()['id']
claims=claim_due(sessions,1)
assert len(claims)==1
started=threading.Event();changed=threading.Event()
async def slow_probe(device):
    started.set()
    await asyncio.to_thread(changed.wait,10)
    return ProbeResult(True,1)
import services.monitoring.worker as worker
worker.probe=slow_probe
def modify_identity():
    assert started.wait(10)
    with sessions() as db:
        lock_discovery(db)
        save_observations(db,db.get(DiscoveryScope,sid),[{'ip':'127.0.0.2','mac':'00:11:22:33:44:55','source':'host.arp'}],utcnow())
        db.commit()
    changed.set()
with ThreadPoolExecutor(max_workers=2) as pool:
    future=pool.submit(modify_identity)
    assert asyncio.run(check_one(sessions,claims[0])) is None
    future.result(timeout=15)
with sessions() as db:
    assert db.get(Device,did).identity_blocked
    assert db.scalar(select(func.count()).select_from(CheckResult).where(CheckResult.device_id==did))==0
    revision=db.get(Device,did).identity_revision
response=api.post(f'/api/v2/inventory/{aid}/identity/confirm',json={'confirmed':True,'ip':'127.0.0.2','expected_revision':revision},headers=headers)
assert response.status_code==200,response.text
batch={'confirmed':True,'asset_ids':[aid]}
with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:api.post(f'/api/v2/lab/rooms/{rid}/assignments',json=batch,headers=headers),range(2)))
assert all(r.status_code==200 for r in results),[r.text for r in results]
with sessions() as db:
    assert db.scalar(select(func.count()).select_from(LabMembership))==1
view=api.get(f'/api/v2/lab/rooms/{rid}',headers=headers)
assert view.status_code==200,view.text
assert view.json()['assets'][0]['state']=='unknown'
command.downgrade(cfg,'0009_discovery');command.upgrade(cfg,'head')
with sessions() as db:
    assert db.get(LabMembership,aid).room_id==rid
    assert db.scalar(select(func.count()).select_from(CheckResult))==1
print(json.dumps({'postgresql':True,'migration_from_actual_0009':True,'legacy_records_preserved':True,
    'inflight_old_ip_result_discarded':True,'identity_confirmation':True,'concurrent_assignment_idempotent':True,
    'rollback_preserved_assignments':True,'room_api_window_query':True,'production_writes':False}))
engine.dispose()
'''


def main():
    suffix=uuid.uuid4().hex
    database='netops_lab_verify_'+suffix
    directory='/tmp/netops-lab-verify-'+suffix
    created=False
    def docker(*args,**kwargs):
        return subprocess.run(['docker',*args],cwd=ROOT,check=True,**kwargs)
    archive=io.BytesIO()
    with tarfile.open(fileobj=archive,mode='w') as tar:
        for folder in ('services','shared'):
            for file in (ROOT/folder).rglob('*'):
                if file.is_file() and '__pycache__' not in file.parts and file.suffix in ('.py','.js','.mjs','.css','.html','.json'):
                    tar.add(file,arcname=file.relative_to(ROOT).as_posix(),recursive=False)
        tar.add(ROOT/'alembic.ini',arcname='alembic.ini')
    try:
        docker('exec',DB_CONTAINER,'createdb','-U','netops',database)
        created=True
        extract="import sys,tarfile,pathlib; p=pathlib.Path("+repr(directory)+"); p.mkdir(); tarfile.open(fileobj=sys.stdin.buffer,mode='r|').extractall(p,filter='data')"
        docker('exec','-i',API_CONTAINER,'python','-c',extract,input=archive.getvalue(),capture_output=True)
        result=docker('exec','-w',directory,API_CONTAINER,'python','-c','DATABASE='+repr(database)+'\n'+VERIFY,capture_output=True,text=True)
        report=json.loads(result.stdout.strip().splitlines()[-1])
        report['disposable_database']=database
        output=ROOT/'backups'/'lab-postgres-verification.json'
        output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
    except subprocess.CalledProcessError as error:
        print(error.stdout or '')
        print(error.stderr or '')
        raise
    finally:
        if created and database=='netops_lab_verify_'+suffix:
            docker('exec',DB_CONTAINER,'dropdb','-U','netops',database)
        # Remove only this invocation's UUID directory under /tmp; application files are untouched.
        cleanup="import pathlib,shutil; p=pathlib.Path("+repr(directory)+"); assert p.parent==pathlib.Path('/tmp') and p.name=='netops-lab-verify-"+suffix+"'; shutil.rmtree(p,ignore_errors=True)"
        docker('exec',API_CONTAINER,'python','-c',cleanup)


if __name__=='__main__':
    main()
