import asyncio
import pytest
from datetime import timedelta
from sqlalchemy import select
from services.monitoring.models import DiscoveryScope, InventoryAsset, Device, utcnow
from services.monitoring.discovery_service import save_observations, inventory_evidence, locate
from tests.test_monitoring_v2 import client, headers
from services.monitoring.db import make_session_factory


def setup(monkeypatch):
    api, engine = client(monkeypatch)
    sessions = make_session_factory(engine)
    with sessions() as db:
        scope = DiscoveryScope(name='isolated', cidr='127.0.0.0/29', settings={})
        db.add(scope); db.commit(); sid=scope.id
    return api,sessions,sid


def test_identity_ip_change_reuse_and_silent_retention(monkeypatch):
    _,sessions,sid=setup(monkeypatch)
    with sessions() as db:
        scope=db.get(DiscoveryScope,sid)
        save_observations(db,scope,[{'ip':'127.0.0.1','source':'icmp','responsive':True}],utcnow())
        save_observations(db,scope,[{'ip':'127.0.0.1','mac':'00:11:22:33:44:55','source':'snmp.arp'}],utcnow())
        assert len(db.scalars(select(InventoryAsset)).all())==1
        save_observations(db,scope,[{'ip':'127.0.0.2','mac':'00:11:22:33:44:55','source':'snmp.arp'}],utcnow())
        save_observations(db,scope,[{'ip':'127.0.0.1','mac':'00:11:22:33:44:66','source':'snmp.arp'}],utcnow())
        save_observations(db,scope,[{'ip':'127.0.0.2','source':'icmp','responsive':False}],utcnow())
        data=inventory_evidence(db)
        assert len(data['assets'])==2
        old=next(a for a in data['assets'] if a['mac'].endswith('55'))
        assert old['latest']['ip']=='127.0.0.2'
        assert old['latest']['responsive'] is False
        assert old['last_seen_at']


def test_location_excludes_uplinks_shared_and_ambiguous():
    mac='00:11:22:33:44:55'
    tables=[{'device_id':1,'macs':[{'mac':mac,'if_index':24}], 'uplinks':[24]},
            {'device_id':2,'macs':[{'mac':mac,'if_index':3}], 'uplinks':[]}]
    assert locate(mac,tables)['candidates']==[{'switch_id':2,'if_index':3,'vlans':[]}]
    assert locate(mac,tables)['status']=='candidate'
    tables[1]['macs'].append({'mac':'00:11:22:33:44:66','if_index':3})
    assert locate(mac,tables)['status']=='shared_port'
    assert locate('00:11:22:33:44:77',tables)['status']=='unknown'


def scope_payload(**changes):
    return {'name':'lab','cidr':'127.0.0.1/32','network_context':'test_network',**changes}


def test_scope_rbac_policy_overlap_and_queue_idempotence(monkeypatch):
    api,engine=client(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/24')
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN','reader')
    path='/api/v2/discovery/scopes'
    assert api.get(path).status_code==401
    assert api.post(path,json=scope_payload(),headers={'Authorization':'Bearer reader'}).status_code==403
    for payload in (scope_payload(cidr='10.1.0.0/24'),scope_payload(cidr='127.0.0.0/16'),
                    scope_payload(concurrency=33),scope_payload(network_context='physical_lan')):
        assert api.post(path,json=payload,headers=headers()).status_code==422
    response=api.post(path,json=scope_payload(),headers=headers())
    assert response.status_code==201,response.text
    sid=response.json()['id']
    assert api.post(path,json=scope_payload(name='overlap',cidr='127.0.0.0/29'),headers=headers()).status_code==409
    jobs=[api.post(f'{path}/{sid}/jobs',headers=headers()).json() for _ in range(2)]
    assert jobs[0]['id']==jobs[1]['id']
    assert api.get('/api/v2/devices',headers=headers()).json()==[]


def test_import_enrollment_atomicity_idempotence_retains_offline(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    payload={'source':'dhcp.lease','origin':'isolated DHCP export','physical_lan_confirmed':True,
        'observed_at':utcnow().isoformat(),'rows':[
            {'ip':'127.0.0.1','mac':'00:11:22:33:44:55','hostname':'measured-name'},
            {'ip':'127.0.0.2','mac':'00:11:22:33:44:66'}]}
    path=f'/api/v2/discovery/scopes/{sid}/evidence'
    assert api.post(path,json={**payload,'physical_lan_confirmed':False},headers=headers()).status_code==422
    assert api.post(path,json={**payload,'observed_at':(utcnow()-timedelta(hours=1)).isoformat()},headers=headers()).status_code==422
    assert api.post(path,json=payload,headers=headers()).status_code==200
    assets=api.get('/api/v2/inventory',headers=headers()).json()['assets']
    assert len(assets)==2 and all(a['latest']['device_type']=='unknown' for a in assets)
    assert api.get('/api/v2/devices',headers=headers()).json()==[]
    items=[{'asset_id':a['id'],'ip':a['latest']['ip'],'name':'asset-'+str(a['id'])} for a in assets]
    batch={'confirmed':True,'items':items}
    assert api.post('/api/v2/inventory/enroll',json={**batch,'items':[items[0],{**items[1],'ip':'127.0.0.7'}]},headers=headers()).status_code==409
    assert api.get('/api/v2/devices',headers=headers()).json()==[]
    assert api.post('/api/v2/inventory/enroll',json={**batch,'confirmed':False},headers=headers()).status_code==422
    response=api.post('/api/v2/inventory/enroll',json=batch,headers=headers())
    assert response.status_code==200,response.text
    assert api.post('/api/v2/inventory/enroll',json=batch,headers=headers()).json()['enrolled'][0]['existing']
    assert len(api.get('/api/v2/devices',headers=headers()).json())==2
    with sessions() as db:
        scope=db.get(DiscoveryScope,sid)
        save_observations(db,scope,[{'ip':'127.0.0.3','mac':assets[0]['mac'],'source':'snmp.arp'}],utcnow())
        save_observations(db,scope,[{'ip':'127.0.0.3','source':'icmp','responsive':False}],utcnow())
        db.commit()
    changed=api.get(f"/api/v2/inventory/{assets[0]['id']}",headers=headers()).json()
    assert changed['ip_change_requires_review']
    assert len(changed['observations'])==3
    assert changed['monitoring_host']==assets[0]['latest']['ip']
    assert len(api.get('/api/v2/devices',headers=headers()).json())==2


def test_duplicate_ip_different_macs_are_never_merged_or_enrolled(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    with sessions() as db:
        save_observations(db,db.get(DiscoveryScope,sid),[
            {'ip':'127.0.0.1','mac':'00:11:22:33:44:55','source':'snmp.arp'},
            {'ip':'127.0.0.1','mac':'00:11:22:33:44:66','source':'snmp.arp'},
            {'ip':'127.0.0.1','source':'icmp','responsive':True}],utcnow())
        db.commit()
    assets=api.get('/api/v2/inventory',headers=headers()).json()['assets']
    # A provisional IP response cannot arbitrate between two conflicting MACs.
    mac_assets=[a for a in assets if a['mac']]
    assert len(mac_assets)==2 and all(a['latest']['conflict'] for a in mac_assets)
    result=api.post('/api/v2/inventory/enroll',json={'confirmed':True,'items':[
        {'asset_id':mac_assets[0]['id'],'ip':'127.0.0.1','name':'conflict'}]},headers=headers())
    assert result.status_code==409


def test_worker_lease_fence_config_change_and_saved_ai_mcp(monkeypatch):
    from services.monitoring.discovery_worker import claim_discovery,run_discovery
    from services.monitoring.models import DiscoveryJob
    from services.monitoring.discovery_ai import discovery_data_events
    from services.monitoring.mcp_server import create_server
    from services.monitoring.admin_mcp import create_admin_server
    from types import SimpleNamespace
    api,sessions,sid=setup(monkeypatch)
    async def isolated(*args):
        return [{'ip':'127.0.0.1','source':'icmp','responsive':True}],[],[]
    monkeypatch.setattr('services.monitoring.discovery_worker.scan',isolated)
    claim=claim_discovery(sessions)
    assert claim and claim_discovery(sessions) is None
    asyncio.run(run_discovery(sessions,claim))
    with sessions() as db:
        assert db.get(DiscoveryJob,claim[0]).status=='completed'
        events=discovery_data_events(db,SimpleNamespace(question='discovery'), 'admin','discovery')
        assert 'postgresql' in ''.join(events) and '127.0.0.1' in ''.join(events)
        db.get(DiscoveryScope,sid).next_run_at=None;db.commit()
    for server in (create_server(sessions),create_admin_server(sessions)):
        result=asyncio.run(server.call_tool('get_discovery',{}))
        assert not result.is_error and len(result.structured_content['assets'])==1
    claim=claim_discovery(sessions)
    async def changed(*args):
        with sessions() as db:
            db.get(DiscoveryScope,sid).settings={'revision':2};db.commit()
        return [{'ip':'127.0.0.2','source':'icmp','responsive':True}],[],[]
    monkeypatch.setattr('services.monitoring.discovery_worker.scan',changed)
    asyncio.run(run_discovery(sessions,claim))
    with sessions() as db:
        assert db.get(DiscoveryJob,claim[0]).status=='cancelled'
        assert len(db.scalars(select(InventoryAsset)).all())==1


def test_import_older_evidence_and_ip_echo_do_not_refresh_hardware_binding(monkeypatch):
    _,sessions,sid=setup(monkeypatch)
    now=utcnow()
    with sessions() as db:
        scope=db.get(DiscoveryScope,sid)
        save_observations(db,scope,[{'ip':'127.0.0.1','mac':'00:11:22:33:44:55','source':'host.arp'}],now-timedelta(seconds=800))
        asset=db.scalar(select(InventoryAsset))
        original=asset.latest['ip_observed_at']
        save_observations(db,scope,[{'ip':'127.0.0.1','source':'icmp','responsive':True}],now)
        assert asset.latest['ip_observed_at']==original
        assert asset.latest['ip_mac_binding_current'] is False
        save_observations(db,scope,[{'ip':'127.0.0.2','mac':asset.mac,'source':'dhcp.lease'}],now-timedelta(seconds=850))
        assert asset.latest['ip']=='127.0.0.1'


def test_lease_expiry_global_single_job_and_runtime_cidr_revocation(monkeypatch):
    from services.monitoring.discovery_worker import claim_discovery
    from services.monitoring.models import DiscoveryJob
    api,sessions,sid=setup(monkeypatch)
    first=claim_discovery(sessions)
    assert claim_discovery(sessions) is None
    with sessions() as db:
        db.get(DiscoveryJob,first[0]).lease_until=utcnow()-timedelta(seconds=1)
        db.add(DiscoveryScope(name='second',cidr='127.0.0.8/29',settings={}))
        db.commit()
    second=claim_discovery(sessions)
    assert second and second[0]!=first[0]
    with sessions() as db:
        assert db.get(DiscoveryJob,first[0]).status=='failed'
    monkeypatch.setenv('ALLOWED_NETWORKS','192.0.2.0/24')
    assert api.post(f'/api/v2/discovery/scopes/{sid}/jobs',headers=headers()).status_code==403


def test_search_pagination_import_scope_and_invalid_enrollment_ip(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    with sessions() as db:
        save_observations(db,db.get(DiscoveryScope,sid),[
            {'ip':f'127.0.0.{i}','mac':f'00:11:22:33:44:{i:02x}','hostname':f'observed-{i}','source':'dhcp.lease'} for i in range(1,5)],utcnow())
        db.commit()
    page=api.get('/api/v2/inventory?limit=2',headers=headers()).json()
    next_page=api.get('/api/v2/inventory?limit=2&before_id='+str(page['next_before_id']),headers=headers()).json()
    assert len(page['assets'])==len(next_page['assets'])==2 and next_page['next_before_id'] is None
    for search in ('observed-1','127.0.0.1','00:11:22:33:44:01'):
        found=api.get('/api/v2/inventory',params={'search':search},headers=headers()).json()
        assert len(found['assets'])==1
    assert api.post('/api/v2/inventory/enroll',headers=headers(),json={'confirmed':True,'items':[
        {'asset_id':page['assets'][0]['id'],'ip':'bad','name':'invalid'}]}).status_code==422
    payload={'source':'host.arp','origin':'isolated','observed_at':utcnow().isoformat(),
        'physical_lan_confirmed':True,'rows':[{'ip':'127.0.0.99','mac':'00:11:22:33:44:55'}]}
    assert api.post(f'/api/v2/discovery/scopes/{sid}/evidence',json=payload,headers=headers()).status_code==403


def test_discovery_concurrency_limit_partial_source_and_cidr_before_probe(monkeypatch):
    from services.monitoring.discovery_collector import scan
    from services.monitoring.probe import ProbeResult
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    active=0;peak=0;called=[]
    async def measured(device):
        nonlocal active,peak
        called.append(device.host);active+=1;peak=max(active,peak)
        await asyncio.sleep(.01)
        active-=1;return ProbeResult(False,error_code='ICMP_UNREACHABLE')
    monkeypatch.setattr('services.monitoring.discovery_collector.probe',measured)
    rows,tables,errors=asyncio.run(scan('127.0.0.0/29',{'concurrency':2,'reverse_dns':False},[]))
    assert peak==2 and len(rows)==6 and not errors
    with pytest.raises(ValueError):asyncio.run(scan('192.0.2.0/24',{},[]))
    assert len(called)==6
