from tests.test_monitoring_v2 import client, headers
from tests.test_discovery import setup
from tests.test_lab_identity import registered
from datetime import timedelta
from sqlalchemy import select
from services.monitoring.models import (Device, InventoryAsset, LabMembership, DiscoveryScope,
    CheckResult, SnmpProfile, SnmpSnapshot, utcnow)
from services.monitoring.db import make_session_factory
from services.monitoring.discovery_service import save_observations
from services.monitoring.repository import save_check
from services.monitoring.probe import ProbeResult


def room_payload(**changes):
    return {'name':'Phòng máy A', 'location':'Tầng 2', 'expected_count':40, **changes}


def test_room_crud_rbac_and_validation(monkeypatch):
    api, _ = client(monkeypatch)
    path='/api/v2/lab/rooms'
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'reader')
    reader={'Authorization':'Bearer reader'}
    assert api.get(path).status_code == 401
    assert api.post(path, json=room_payload(), headers=reader).status_code == 403
    assert api.post(path, json=room_payload(expected_count=-1), headers=headers()).status_code == 422
    result=api.post(path, json=room_payload(), headers=headers())
    assert result.status_code == 201, result.text
    rid=result.json()['id']
    assert api.post(path, json=room_payload(), headers=headers()).status_code == 409
    assert api.get(path, headers=reader).json()['rooms'][0]['expected_count'] == 40
    assert api.put(f'{path}/{rid}', json=room_payload(name='Phòng B', archived=True), headers=headers()).status_code == 200
    assert api.get(path, headers=headers()).json()['rooms'] == []
    assert api.get(path+'?include_archived=true', headers=headers()).json()['rooms'][0]['archived']
    assert api.get(f'{path}/{rid}', headers=headers()).json()['assets'] == []


def create_room(api, **changes):
    response=api.post('/api/v2/lab/rooms',json=room_payload(**changes),headers=headers())
    assert response.status_code==201,response.text
    return response.json()['id']


def test_assignment_atomic_transfer_and_unassign_preserve_inventory(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    did,aid=registered(sessions,sid)
    rid=create_room(api)
    other=create_room(api,name='Phòng B')
    path=f'/api/v2/lab/rooms/{rid}/assignments'
    assert api.post(path,json={'asset_ids':[aid,999],'confirmed':True},headers=headers()).status_code==404
    with sessions() as db:
        assert db.scalars(select(LabMembership)).all()==[]
    assert api.post(path,json={'asset_ids':[aid],'confirmed':False},headers=headers()).status_code==422
    for _ in range(2):
        assert api.post(path,json={'asset_ids':[aid],'confirmed':True},headers=headers()).status_code==200
    move=f'/api/v2/lab/rooms/{other}/assignments'
    assert api.post(move,json={'asset_ids':[aid],'confirmed':True},headers=headers()).status_code==409
    assert api.post(move,json={'asset_ids':[aid],'confirmed':True,'replace_existing':True},headers=headers()).status_code==200
    assert api.get(f'/api/v2/lab/rooms/{rid}',headers=headers()).json()['counts']['assigned']==0
    assert api.post(f'/api/v2/lab/rooms/{other}/unassignments',json={'asset_ids':[aid],'confirmed':True},headers=headers()).status_code==200
    with sessions() as db:
        assert db.get(InventoryAsset,aid) and db.get(Device,did)


def suggested_fixture(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    did,aid=registered(sessions,sid)
    with sessions() as db:
        switch=Device(name='switch',host='127.0.0.3',service_type='icmp',target_kind='switch',authorized=True)
        db.add(switch);db.flush();swid=switch.id
        asset=db.get(InventoryAsset,aid)
        asset.latest={**asset.latest,'location':{'status':'candidate','candidates':[{'switch_id':swid,'if_index':3}],
            'observed_at':utcnow().isoformat(),'excluded_uplinks':[]}}
        db.commit()
    rid=create_room(api,switch_id=swid,port_indexes=[3,4],uplink_indexes=[24])
    return api,sessions,rid,aid,swid


def test_suggestions_never_assign_without_confirmation_and_fence_changed_evidence(monkeypatch):
    api,sessions,rid,aid,_=suggested_fixture(monkeypatch)
    suggestion=api.get('/api/v2/lab/suggestions',headers=headers()).json()['suggestions'][0]
    with sessions() as db:
        assert db.get(LabMembership,aid) is None
        asset=db.get(InventoryAsset,aid)
        asset.latest={**asset.latest,'location':{**asset.latest['location'],'observed_at':utcnow().isoformat()}}
        db.commit()
    path=f'/api/v2/lab/rooms/{rid}/suggestions/confirm'
    payload={'confirmed':True,'items':[{'asset_id':aid,'digest':suggestion['digest']}]}
    assert api.post(path,json=payload,headers=headers()).status_code==409
    payload['items'][0]['digest']=api.get('/api/v2/lab/suggestions',headers=headers()).json()['suggestions'][0]['digest']
    assert api.post(path,json=payload,headers=headers()).status_code==200
    assert api.get(f'/api/v2/lab/rooms/{rid}',headers=headers()).json()['counts']['assigned']==1


def test_suggestions_reject_ambiguous_shared_stale_uplink_and_room_changes(monkeypatch):
    api,sessions,rid,aid,swid=suggested_fixture(monkeypatch)
    create_room(api,name='Phòng B',switch_id=swid,port_indexes=[3])
    suggestion=api.get('/api/v2/lab/suggestions',headers=headers()).json()['suggestions'][0]
    assert suggestion['ambiguous']
    payload={'confirmed':True,'items':[{'asset_id':aid,'digest':suggestion['digest']}]}
    assert api.post(f'/api/v2/lab/rooms/{rid}/suggestions/confirm',json=payload,headers=headers()).status_code==409
    for change in ({'status':'shared_port'},{'observed_at':(utcnow()-timedelta(hours=1)).isoformat()},
                   {'excluded_uplinks':[{'switch_id':swid,'if_index':3}]}):
        with sessions() as db:
            asset=db.get(InventoryAsset,aid)
            asset.latest={**asset.latest,'location':{**asset.latest['location'],**change}}
            db.commit()
        assert api.get('/api/v2/lab/suggestions',headers=headers()).json()['suggestions']==[]


def test_room_states_measurement_and_snmp_uplink(monkeypatch):
    api,sessions,rid,aid,swid=suggested_fixture(monkeypatch)
    api.post(f'/api/v2/lab/rooms/{rid}/assignments',json={'confirmed':True,'asset_ids':[aid]},headers=headers())
    path=f'/api/v2/lab/rooms/{rid}'
    assert api.get(path,headers=headers()).json()['assets'][0]['state']=='unknown'
    with sessions() as db:
        device=db.get(Device,db.get(InventoryAsset,aid).monitoring_device_id)
        save_check(db,device,ProbeResult(False,error_code='ICMP_UNREACHABLE'))
        db.add(SnmpProfile(device_id=swid,secret_ref='test-only',version='2c',revision=1))
        db.add(SnmpSnapshot(device_id=swid,target_host='127.0.0.3',profile_revision=1,ok=True,
            data={'interfaces':[{'if_index':24,'name':'uplink','oper_status':1,'in_bps':1200,'out_bps':3400}]}))
        db.commit()
    result=api.get(path,headers=headers()).json()
    assert result['assets'][0]['state']=='no_response'
    assert result['switch']['state']=='responsive'
    assert result['switch']['uplinks'][0]['out_bps']==3400
    with sessions() as db:
        check=db.scalar(select(CheckResult));check.checked_at=utcnow()-timedelta(hours=1)
        db.commit()
    assert api.get(path,headers=headers()).json()['assets'][0]['state']=='stale'
    with sessions() as db:
        device=db.get(Device,db.get(InventoryAsset,aid).monitoring_device_id);device.enabled=False
        db.commit()
    assert api.get(path,headers=headers()).json()['assets'][0]['state']=='unmonitored'


def test_viewer_cannot_assign_or_confirm_identity(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    _,aid=registered(sessions,sid)
    rid=create_room(api)
    monkeypatch.setenv('MONITOR_OPERATOR_TOKEN','op')
    op={'Authorization':'Bearer op'}
    assert api.post(f'/api/v2/lab/rooms/{rid}/assignments',json={'asset_ids':[aid],'confirmed':True},headers=op).status_code==403
    assert api.post(f'/api/v2/inventory/{aid}/identity/confirm',json={'confirmed':True,'expected_revision':1,'ip':'127.0.0.1'},headers=op).status_code==403


def test_same_ip_reconfirmation_invalidates_old_snmp_evidence(monkeypatch):
    api,sessions,rid,aid,swid=suggested_fixture(monkeypatch)
    with sessions() as db:
        db.add(SnmpProfile(device_id=swid,secret_ref='test-only',revision=1))
        db.add(SnmpSnapshot(device_id=swid,target_host='127.0.0.3',profile_revision=1,ok=True,
            measured_at=utcnow()-timedelta(seconds=20),data={'interfaces':[{'if_index':24,'in_bps':999,'out_bps':888}]}))
        db.get(Device,swid).identity_changed_at=utcnow()
        db.commit()
    view=api.get(f'/api/v2/lab/rooms/{rid}',headers=headers()).json()
    assert view['switch']['state']=='unknown'
    assert view['switch']['uplinks']==[]
    assert not api.get(f'/api/v2/devices/{swid}/snmp',headers=headers()).json()['snapshots'][0]['current_configuration']
