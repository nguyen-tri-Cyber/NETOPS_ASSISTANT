import asyncio
import copy
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from services.monitoring.models import Device, SnmpProfile, SnmpSnapshot, Incident, utcnow
from services.monitoring.db import make_session_factory
from services.monitoring.snmp_service import claim_snmp_due, poll_snmp, add_rates
from services.monitoring.snmp_collector import SnmpError, load_secret
from tests.test_monitoring_v2 import client, headers


def inventory(monkeypatch):
    api, engine = client(monkeypatch)
    data = {'name':'SNMP switch', 'host':'127.0.0.1','service_type':'icmp',
        'target_category':'infrastructure','target_kind':'switch','authorized':True}
    response = api.post('/api/v2/devices',json=data,headers=headers())
    assert response.status_code == 201, response.text
    return api, make_session_factory(engine), response.json()['id']


def test_secret_reference_is_confined_and_errors_do_not_echo_secret(tmp_path, monkeypatch):
    monkeypatch.setenv('SNMP_SECRET_DIR',str(tmp_path))
    for name in ('../.env','password-value','C:/secret'):
        with pytest.raises(SnmpError,match='^SECRET_UNAVAILABLE$'):
            load_secret(name)


def test_config_test_before_save_and_roles(monkeypatch):
    api, sessions, did = inventory(monkeypatch)
    path = f'/api/v2/devices/{did}/snmp'
    payload = {'secret_ref':'lab-switch','version':'3'}
    assert api.get(path).status_code == 401
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN','reader')
    assert api.put(path+'/config',json=payload,headers={'Authorization':'Bearer reader'}).status_code == 403
    async def failure(*args,**kwargs):
        raise SnmpError('SNMP_TIMEOUT')
    monkeypatch.setattr('services.monitoring.snmp_api.collect',failure)
    assert api.put(path+'/config',json=payload,headers=headers()).status_code == 502
    assert not api.get(path,headers=headers()).json()['configured']
    async def success(*args,**kwargs):
        return {'system':{'uptime_ticks':123}}
    monkeypatch.setattr('services.monitoring.snmp_api.collect',success)
    assert api.post(path+'/test',json=payload,headers=headers()).json()['ok']
    assert api.put(path+'/config',json=payload,headers=headers()).status_code == 200
    evidence = api.get(path,headers=headers()).json()
    assert evidence['configured'] and evidence['snapshots'] == []
    assert 'secret_ref' not in str(evidence)
    assert api.put(path+'/config',json={**payload,'community':'do-not-accept'},headers=headers()).status_code == 422


def test_poll_history_separate_incidents_and_recovery(monkeypatch):
    api, sessions, did = inventory(monkeypatch)
    with sessions() as db:
        db.add(SnmpProfile(device_id=did,secret_ref='lab',watched_interfaces=[1]))
        db.add(Incident(device_id=did,source='availability',summary='ICMP failure'))
        db.commit()
    result = {'system':{'uptime_ticks':100},'interfaces':[
        {'if_index':1,'name':'Gi1','admin_status':1,'oper_status':2},
        {'if_index':2,'admin_status':1,'oper_status':2}], 'macs':[]}
    async def collect(*args,**kwargs):
        return copy.deepcopy(result)
    monkeypatch.setattr('services.monitoring.snmp_service.collect',collect)
    async def poll():
        with sessions() as db:
            db.get(SnmpProfile,did).next_poll_at=None
            db.commit()
        claims = claim_snmp_due(sessions,2)
        assert len(claims)==1
        assert claim_snmp_due(sessions,2)==[]
        await poll_snmp(sessions,claims[0])
    for _ in range(3):
        asyncio.run(poll())
    with sessions() as db:
        assert {i.source for i in db.scalars(select(Incident))} == {'availability','snmp:if:1'}
    result['interfaces'][0]['oper_status']=1
    for _ in range(2):
        asyncio.run(poll())
    async def fail(*args,**kwargs):
        raise SnmpError('SNMP_TIMEOUT')
    monkeypatch.setattr('services.monitoring.snmp_service.collect',fail)
    for _ in range(3):
        asyncio.run(poll())
    with sessions() as db:
        assert {i.source for i in db.scalars(select(Incident).where(Incident.recovered_at.is_(None)))} == {'availability','snmp'}
    monkeypatch.setattr('services.monitoring.snmp_service.collect',collect)
    for _ in range(2):
        asyncio.run(poll())
    with sessions() as db:
        assert {i.source for i in db.scalars(select(Incident).where(Incident.recovered_at.is_(None)))} == {'availability'}
    evidence = api.get(f'/api/v2/devices/{did}/snmp?limit=2',headers=headers()).json()
    assert len(evidence['snapshots'])==2 and evidence['next_before_id']


def test_late_poll_cannot_write_after_profile_revision_changes(monkeypatch):
    api, sessions, did = inventory(monkeypatch)
    with sessions() as db:
        db.add(SnmpProfile(device_id=did,secret_ref='lab'))
        db.commit()
    claim = claim_snmp_due(sessions,1)[0]
    async def edit_during_collection(*args,**kwargs):
        with sessions() as db:
            db.get(SnmpProfile,did).revision+=1
            db.commit()
        return {'system':{'uptime_ticks':100},'interfaces':[]}
    monkeypatch.setattr('services.monitoring.snmp_service.collect',edit_during_collection)
    asyncio.run(poll_snmp(sessions,claim))
    with sessions() as db:
        assert db.scalar(select(SnmpSnapshot)) is None


def test_rates_reset_when_uptime_or_discontinuity_changes():
    now=utcnow()
    interface={'if_index':1,'name':'Gi1','description':'port','speed_bps':1000000,
        'in_octets64':100,'out_octets64':200,'discontinuity_ticks':0}
    previous=SimpleNamespace(measured_at=now-timedelta(seconds=10),data={
        'system':{'uptime_ticks':1000},'interfaces':[interface]})
    data={'system':{'uptime_ticks':2000},'interfaces':[{**interface,'in_octets64':200}]}
    add_rates(data,previous,now)
    assert data['interfaces'][0]['in_bps']==80
    data['system']['uptime_ticks']=5
    add_rates(data,previous,now)
    assert data['interfaces'][0]['in_bps'] is None


def test_snmp_notification_does_not_report_icmp_as_the_cause(monkeypatch):
    from services.monitoring.notify import format_notification_text
    from services.monitoring.models import Notification, CheckResult
    api,sessions,did=inventory(monkeypatch)
    with sessions() as db:
        db.add(CheckResult(device_id=did,ok=False,error_code='ICMP_UNREACHABLE'))
        incident=Incident(device_id=did,source='snmp:if:1',summary='SNMP port link down')
        db.add(incident);db.flush()
        message=format_notification_text(db,Notification(event='opened'),incident,db.get(Device,did))
        assert 'SNMP' in message
        assert 'ICMP' not in message


def test_ai_and_mcp_read_only_saved_snmp_evidence(monkeypatch):
    from services.monitoring.mcp_server import create_server
    from services.monitoring.snmp_ai import snmp_data_events
    from services.monitoring.ai_reader import normalized
    api,sessions,did=inventory(monkeypatch)
    with sessions() as db:
        db.add(SnmpSnapshot(device_id=did,ok=True,profile_revision=1,target_host='127.0.0.1',data={
            'system':{'uptime_ticks':1},'interfaces':[{'if_index':1,'oper_status':2,'in_errors':7,'in_bps':None}]}))
        db.commit()
        events=snmp_data_events(db,SimpleNamespace(device_id=did,question='Lịch sử băng thông ifIndex 1'),
            'admin',normalized('Lịch sử băng thông ifIndex 1'))
        assert 'chưa có dữ liệu' in str(events) and 'chưa xác định nguyên nhân gốc' in str(events)
    server=create_server(sessions)
    async def read():
        result=await server.call_tool('get_snmp',{'device_id':did})
        assert result.structured_content['snapshots'][0]['data']['interfaces'][0]['in_errors']==7
        assert 'secret_ref' not in str(result)
        assert not any('set' in t.name.lower() or 'config' in t.name.lower() for t in await server.list_tools())
    asyncio.run(read())


def test_historical_snapshot_is_not_relabelled_as_current_after_host_edit(monkeypatch):
    from services.monitoring.snmp_service import snmp_evidence
    api,sessions,did=inventory(monkeypatch)
    with sessions() as db:
        db.add(SnmpProfile(device_id=did,secret_ref='lab'))
        db.add(SnmpSnapshot(device_id=did,ok=True,profile_revision=1,target_host='127.0.0.1',data={}))
        db.commit()
        assert snmp_evidence(db,did)['snapshots'][0]['current_configuration'] is True
        db.get(Device,did).host='127.0.0.2'
        db.commit()
        assert snmp_evidence(db,did)['snapshots'][0]['current_configuration'] is False
