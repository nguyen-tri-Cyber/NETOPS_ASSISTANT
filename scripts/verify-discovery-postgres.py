"""Verify backup migration and concurrent enrollment in a UUID-owned disposable DB only."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backup',required=True)
    parser.add_argument('--output',default='backups/discovery-postgres-verification.json')
    args=parser.parse_args()
    source=Path(args.backup).resolve()
    manifest=json.loads(source.with_suffix(source.suffix+'.json').read_text())
    if hashlib.sha256(source.read_bytes()).hexdigest()!=manifest['sha256']:
        raise SystemExit('Backup checksum mismatch')
    database='netops_discovery_verify_'+uuid.uuid4().hex
    created=False
    def docker(*parts,**kwargs):
        return subprocess.run(['docker',*parts],cwd=ROOT,check=True,**kwargs)
    try:
        docker('exec','netops-product-monitor-db-1','createdb','-U','netops',database)
        created=True
        with source.open('rb') as stream:
            docker('exec','-i','netops-product-monitor-db-1','pg_restore','-U','netops','-d',database,
                '--single-transaction','--exit-on-error','--no-owner','--no-privileges',stdin=stream)
        code=r'''
import os,json
from sqlalchemy import create_engine,text,select,func
from sqlalchemy.engine import make_url
from alembic import command
from alembic.config import Config
from concurrent.futures import ThreadPoolExecutor
from starlette.testclient import TestClient
from services.monitoring.main import create_app
from services.monitoring.db import make_session_factory
from services.monitoring.models import DiscoveryScope,InventoryAsset,utcnow
from services.monitoring.discovery_service import save_observations
from services.monitoring.discovery_worker import claim_discovery

os.environ['MONITOR_DATABASE_URL']=make_url(os.environ['MONITOR_DATABASE_URL']).set(database=DATABASE).render_as_string(hide_password=False)
os.environ['ALLOWED_NETWORKS']='127.0.0.0/24'
engine=create_engine(os.environ['MONITOR_DATABASE_URL'])
tables=['devices','check_results','incidents','api_users','snmp_profiles','snmp_snapshots']
def counts():
    with engine.connect() as db:return {t:db.execute(text('SELECT count(*) FROM '+t)).scalar() for t in tables}
before=counts()
cfg=Config('alembic.ini');command.upgrade(cfg,'head')
assert counts()==before
sessions=make_session_factory(engine)
with sessions() as db:
    scope=DiscoveryScope(name='isolated-verification-only',cidr='127.0.0.23/32',enabled=True,settings={'network_context':'test_network'})
    db.add(scope);db.flush()
    save_observations(db,scope,[{'ip':'127.0.0.23','mac':'00:11:22:33:44:55','source':'dhcp.lease','origin':'isolated fixture'}],utcnow())
    asset=db.scalar(select(InventoryAsset));aid=asset.id
    db.commit()
with ThreadPoolExecutor(max_workers=2) as pool:
    claims=list(pool.map(lambda _:claim_discovery(sessions),range(2)))
assert sum(c is not None for c in claims)==1,claims
client=TestClient(create_app(engine))
headers={'Authorization':'Bearer '+os.environ['MONITOR_ADMIN_TOKEN']}
batch={'confirmed':True,'items':[{'asset_id':aid,'ip':'127.0.0.23','name':'isolated-enrollment-only'}]}
with ThreadPoolExecutor(max_workers=2) as pool:
    responses=list(pool.map(lambda _:client.post('/api/v2/inventory/enroll',json=batch,headers=headers),range(2)))
assert all(r.status_code==200 for r in responses),[r.status_code for r in responses]
assert sum(r.json()['enrolled'][0]['existing'] for r in responses)==1
with sessions() as db:
    assert db.scalar(select(func.count()).select_from(InventoryAsset))==1
    assert db.get(InventoryAsset,aid).monitoring_device_id
command.downgrade(cfg,'0008_snmp');command.upgrade(cfg,'head')
with sessions() as db:assert db.get(InventoryAsset,aid).mac=='00:11:22:33:44:55'
after=counts();assert after['devices']==before['devices']+1
assert all(after[t]==before[t] for t in tables if t!='devices')
print(json.dumps({'database':DATABASE,'isolated':True,'restored_counts':before,'post_fixture_counts':after,
 'migration_preserved_existing_data':True,'rollback_preserved_discovery':True,'concurrent_single_job':True,
 'concurrent_enrollment_idempotent':True,'production_writes':False,'head':'0009_discovery'}))
'''
        result=docker('compose','run','--rm','--no-deps','-T','monitor-api','python','-c',
            'DATABASE='+repr(database)+'\n'+code,capture_output=True,text=True)
        report=json.loads(result.stdout.strip().splitlines()[-1])
        report['backup_sha256']=manifest['sha256']
        Path(args.output).write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report))
    finally:
        # Only drop the UUID database this invocation successfully created.
        if created and database.startswith('netops_discovery_verify_') and len(database)==56:
            docker('exec','netops-product-monitor-db-1','dropdb','-U','netops',database)


if __name__=='__main__':main()
