"""Test-only fixtures. Never seed the running product database."""
import asyncio
from datetime import timedelta
from sqlalchemy import select
from tests.test_discovery import setup
from services.monitoring.models import Device, InventoryAsset, DiscoveryScope, CheckResult, Incident, Notification, utcnow
from services.monitoring.discovery_service import save_observations
from services.monitoring.repository import save_check
from services.monitoring.probe import ProbeResult
from services.monitoring.worker import claim_due, check_one
from tests.test_monitoring_v2 import headers


def registered(sessions, sid):
    with sessions() as db:
        device = Device(name='registered', host='127.0.0.1', service_type='icmp', authorized=True)
        db.add(device); db.flush()
        scope = db.get(DiscoveryScope, sid)
        save_observations(db, scope, [{'ip':device.host, 'mac':'00:11:22:33:44:55', 'source':'snmp.arp'}], utcnow())
        asset = db.scalar(select(InventoryAsset))
        asset.monitoring_device_id = device.id
        db.commit()
        return device.id, asset.id


def test_ip_change_blocks_old_ip_and_late_result(monkeypatch):
    _, sessions, sid = setup(monkeypatch)
    did, aid = registered(sessions, sid)
    claims = claim_due(sessions, 1)
    async def changed(device):
        with sessions() as db:
            save_observations(db, db.get(DiscoveryScope, sid), [
                {'ip':'127.0.0.2','mac':'00:11:22:33:44:55','source':'snmp.arp'}], utcnow())
            db.commit()
        return ProbeResult(True, 1)
    monkeypatch.setattr('services.monitoring.worker.probe', changed)
    assert asyncio.run(check_one(sessions, claims[0])) is None
    with sessions() as db:
        assert db.get(Device, did).status == 'unknown'
        assert db.get(Device, did).identity_blocked
        assert db.scalars(select(CheckResult)).all() == []
    assert claim_due(sessions, 1) == []


def test_conflict_ip_reuse_locks_registered_owner(monkeypatch):
    _, sessions, sid = setup(monkeypatch)
    did, _ = registered(sessions, sid)
    with sessions() as db:
        save_observations(db, db.get(DiscoveryScope, sid), [
            {'ip':'127.0.0.1','mac':'00:11:22:33:44:66','source':'host.arp'}], utcnow())
        db.commit()
        assert db.get(Device, did).identity_blocked


def test_older_result_never_overwrites_newer_check(monkeypatch):
    _, sessions, sid = setup(monkeypatch)
    did, _ = registered(sessions, sid)
    with sessions() as db:
        device = db.get(Device, did)
        now = utcnow()
        assert save_check(db, device, ProbeResult(False, None), started_at=now)
        assert save_check(db, device, ProbeResult(True, 1), started_at=now-timedelta(seconds=30)) is None
        assert device.status == 'offline'
        assert len(db.scalars(select(CheckResult)).all()) == 1


def test_reconfirmation_requires_revision_fresh_binding_and_does_not_reuse_history(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    did,aid=registered(sessions,sid)
    with sessions() as db:
        save_check(db,db.get(Device,did),ProbeResult(True,1))
        save_observations(db,db.get(DiscoveryScope,sid),[
            {'ip':'127.0.0.2','mac':'00:11:22:33:44:55','source':'host.arp'}],utcnow())
        db.commit();revision=db.get(Device,did).identity_revision
    path=f'/api/v2/inventory/{aid}/identity/confirm'
    payload={'confirmed':True,'expected_revision':revision,'ip':'127.0.0.2'}
    assert api.post(path,json={**payload,'expected_revision':revision-1},headers=headers()).status_code==409
    assert api.post(path,json=payload,headers=headers()).status_code==200
    assert api.post(path,json=payload,headers=headers()).status_code==409
    with sessions() as db:
        device=db.get(Device,did)
        assert device.host=='127.0.0.2' and not device.identity_blocked and device.status=='unknown'
        assert len(db.scalars(select(CheckResult)).all())==1
        from services.monitoring.lab_service import asset_views
        assert asset_views(db,[db.get(InventoryAsset,aid)])[0]['state']=='unknown'


def test_new_identity_has_its_own_evidence_and_failure_threshold(monkeypatch):
    api, sessions, sid = setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.0/29')
    did, aid = registered(sessions, sid)
    failed = ProbeResult(False, error_code='ICMP_UNREACHABLE')
    with sessions() as db:
        save_check(db, db.get(Device, did), failed)
        save_check(db, db.get(Device, did), failed)
        save_observations(db, db.get(DiscoveryScope, sid), [
            {'ip': '127.0.0.2', 'mac': '00:11:22:33:44:55', 'source': 'host.arp'},
        ], utcnow())
        db.commit()
        revision = db.get(Device, did).identity_revision

    base = f'/api/v2/devices/{did}'
    assert api.post(f'/api/v2/inventory/{aid}/identity/confirm', headers=headers(), json={
        'confirmed': True, 'ip': '127.0.0.2', 'expected_revision': revision,
    }).status_code == 200
    assert api.get(f'{base}/evidence', headers=headers()).json()['evidence']['checks'] == []
    assert len(api.get(f'{base}/checks', headers=headers()).json()) == 2
    with sessions() as db:
        device = db.get(Device, did)
        save_check(db, device, failed)
        assert db.scalars(select(Incident)).all() == []
        save_check(db, device, failed)
        save_check(db, device, failed)
        assert db.scalar(select(Incident)).failure_count == 3


def test_new_identity_does_not_recover_an_old_incident(monkeypatch):
    api, sessions, sid = setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.0/29')
    did, aid = registered(sessions, sid)
    with sessions() as db:
        device = db.get(Device, did)
        for _ in range(3):
            save_check(db, device, ProbeResult(False))
        original_id = db.scalar(select(Incident.id))
        db.add(Notification(incident_id=original_id, event='opened', channel='telegram'))
        db.commit()
        revision = device.identity_revision

    assert api.post(f'/api/v2/inventory/{aid}/identity/confirm', headers=headers(), json={
        'confirmed': True, 'ip': '127.0.0.1', 'expected_revision': revision,
    }).status_code == 200
    assert api.get('/api/v2/incidents?open_only=true', headers=headers()).json() == []
    assert api.post(f'/api/v2/incidents/{original_id}/acknowledge', headers=headers()).status_code == 409
    with sessions() as db:
        device = db.get(Device, did)
        for _ in range(2):
            save_check(db, device, ProbeResult(True, 1))
        for _ in range(3):
            save_check(db, device, ProbeResult(False))
        old = db.get(Incident, original_id)
        assert old.recovered_at is None and old.superseded_at is not None
        assert db.scalar(select(Notification.status)) == 'cancelled'
        active = api.get('/api/v2/incidents?open_only=true', headers=headers()).json()
        assert len(active) == 1 and active[0]['id'] != original_id
        from services.agent.grounding import build_grounding
        from services.monitoring.intelligence import context_for
        from shared.product_contracts import ProductChatInput
        context = context_for(db, ProductChatInput(question='Phân tích sự cố cũ', incident_id=original_id))
        assert context['targets'] == []
        assert 'selected_device' not in context['evidence']
        brief = build_grounding(context['evidence'], [])['briefs'][f'incident-{original_id}']
        assert 'đã kết thúc khi thay đổi định danh' in brief


def test_admin_retires_expired_binding_and_enrolls_a_different_mac(monkeypatch):
    api, sessions, sid = setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.0/29')
    did, old_id = registered(sessions, sid)
    expired = utcnow() - timedelta(hours=1)
    ip = '127.0.0.1'
    old_row = {'ip': ip, 'mac': '00:11:22:33:44:55', 'source': 'host.arp'}
    new_row = {'ip': ip, 'mac': '00:11:22:33:44:66', 'source': 'host.arp'}
    with sessions() as db:
        old = db.get(InventoryAsset, old_id)
        old.last_seen_at = expired
        old.latest = {**old.latest, 'ip_observed_at': expired.isoformat()}
        save_observations(db, db.get(DiscoveryScope, sid), [new_row], utcnow())
        new_id = db.scalar(select(InventoryAsset.id).where(InventoryAsset.mac == new_row['mac']))
        db.commit()

    retire = f'/api/v2/inventory/{old_id}/identity/retire-binding'
    enrollment = {'confirmed': True, 'items': [{'asset_id': new_id, 'ip': ip, 'name': 'Replacement'}]}
    assert api.post('/api/v2/inventory/enroll', headers=headers(), json=enrollment).status_code == 409
    payload = {'confirmed': True, 'ip': ip, 'observed_at': expired.isoformat(), 'reason': 'DHCP lease expired'}
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'reader')
    assert api.post(retire, headers={'Authorization': 'Bearer reader'}, json=payload).status_code == 403
    assert api.post(retire, headers=headers(), json={
        **payload, 'observed_at': (expired - timedelta(seconds=1)).isoformat(),
    }).status_code == 409
    assert api.post(retire, headers=headers(), json=payload).status_code == 200
    assert api.post(retire, headers=headers(), json=payload).status_code == 200
    response = api.post('/api/v2/inventory/enroll', headers=headers(), json=enrollment)
    assert response.status_code == 200, response.text
    new_device_id = response.json()['enrolled'][0]['device_id']
    assert new_device_id != did

    with sessions() as db:
        scope = db.get(DiscoveryScope, sid)
        save_observations(db, scope, [old_row], expired + timedelta(minutes=1))
        save_observations(db, scope, [{'ip': ip, 'source': 'icmp', 'responsive': True}], utcnow())
        db.commit()
        old = db.get(InventoryAsset, old_id)
        assert old.binding_ended_at is not None and old.monitoring_device_id == did
        assert db.get(Device, did).identity_blocked
        assert not db.get(Device, new_device_id).identity_blocked
        assert save_check(db, db.get(Device, new_device_id), ProbeResult(True, 1))
    detail = api.get(f'/api/v2/inventory/{old_id}', headers=headers()).json()
    assert len(detail['observations']) >= 2
    assert detail['binding_ended_at']
    assert sum(row['data'].get('binding_ended_at') is not None for row in detail['observations']) == 1
    assert any('admin.binding_retired' in row['data'].get('sources', []) for row in detail['observations'])
    with sessions() as db:
        save_observations(db, db.get(DiscoveryScope, sid), [old_row], utcnow())
        db.commit()
        assert db.get(InventoryAsset, old_id).binding_ended_at is None
        assert db.get(Device, new_device_id).identity_blocked
        assert db.get(Device, did).identity_blocked


def test_retirement_refuses_recent_binding_and_reused_ip_needs_new_mac(monkeypatch):
    api, sessions, sid = setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.0/29')
    _, aid = registered(sessions, sid)
    path = f'/api/v2/inventory/{aid}/identity/retire-binding'
    asset = api.get(f'/api/v2/inventory/{aid}', headers=headers()).json()
    payload = {'confirmed': True, 'ip': '127.0.0.1', 'observed_at': asset['latest']['ip_observed_at'],
               'reason': 'DHCP lease expired'}
    assert api.post(path, headers=headers(), json=payload).status_code == 409
    expired = utcnow() - timedelta(hours=1)
    with sessions() as db:
        old = db.get(InventoryAsset, aid)
        old.latest = {**old.latest, 'ip_observed_at': expired.isoformat()}
        db.commit()
    assert api.post(path, headers=headers(), json={**payload, 'observed_at': expired.isoformat()}).status_code == 200
    with sessions() as db:
        save_observations(db, db.get(DiscoveryScope, sid), [
            {'ip': payload['ip'], 'source': 'icmp', 'responsive': True},
        ], utcnow())
        provisional = db.scalar(select(InventoryAsset).where(InventoryAsset.mac.is_(None)))
        db.commit()
        provisional_id = provisional.id
    assert api.post('/api/v2/inventory/enroll', headers=headers(), json={
        'confirmed': True, 'items': [{'asset_id': provisional_id, 'ip': payload['ip'], 'name': 'ICMP only'}],
    }).status_code == 409


def test_manual_check_does_not_probe_a_blocked_identity(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    did,_=registered(sessions,sid)
    with sessions() as db:
        save_observations(db,db.get(DiscoveryScope,sid),[
            {'ip':'127.0.0.2','mac':'00:11:22:33:44:55','source':'snmp.arp'}],utcnow())
        db.commit()
    async def must_not_probe(*args):
        raise AssertionError('Blocked identity was probed')
    monkeypatch.setattr('services.monitoring.main.probe',must_not_probe)
    assert api.post(f'/api/v2/devices/{did}/check',headers=headers()).status_code==409


def test_configuration_change_during_manual_probe_discards_result(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    did,_=registered(sessions,sid)
    async def mutate(device):
        with sessions() as db:
            current=db.get(Device,did)
            current.host='127.0.0.2';current.identity_revision+=1
            db.commit()
        return ProbeResult(True,1)
    monkeypatch.setattr('services.monitoring.main.probe',mutate)
    assert api.post(f'/api/v2/devices/{did}/check',headers=headers()).status_code==409
    with sessions() as db:
        assert db.scalars(select(CheckResult)).all()==[]


def test_blocked_identity_also_prevents_diagnostics(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    did,_=registered(sessions,sid)
    with sessions() as db:
        db.get(Device,did).identity_blocked=True
        db.commit()
    async def forbidden(*args):
        raise AssertionError('Blocked diagnostic must not probe')
    monkeypatch.setattr('services.monitoring.product_api.probe',forbidden)
    response=api.post(f'/api/v2/devices/{did}/diagnostics',json={'protocol':'icmp'},headers=headers())
    assert response.status_code==409


def test_same_ip_confirmation_fences_an_inflight_snapshot(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    did,aid=registered(sessions,sid)
    with sessions() as old:
        snapshot=old.get(Device,did)
        started=utcnow()
        response=api.post(f'/api/v2/inventory/{aid}/identity/confirm',json={
            'confirmed':True,'ip':'127.0.0.1','expected_revision':snapshot.identity_revision},headers=headers())
        assert response.status_code==200,response.text
        assert save_check(old,snapshot,ProbeResult(True,1),started_at=started) is None
    with sessions() as db:
        assert db.get(Device,did).status=='unknown'
        assert db.scalars(select(CheckResult)).all()==[]


def test_confirmation_rejects_stale_conflicting_and_echo_only_binding(monkeypatch):
    api,sessions,sid=setup(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    _,aid=registered(sessions,sid)
    for change in ({'conflict':True},{'ip_observed_at':(utcnow()-timedelta(hours=1)).isoformat()},
                   {'ip_mac_binding_current':False}):
        with sessions() as db:
            asset=db.get(InventoryAsset,aid)
            asset.latest={**asset.latest,'conflict':False,'ip_observed_at':utcnow().isoformat(),
                          'ip_mac_binding_current':True,**change}
            db.commit()
        response=api.post(f'/api/v2/inventory/{aid}/identity/confirm',json={
            'confirmed':True,'expected_revision':1,'ip':'127.0.0.1'},headers=headers())
        assert response.status_code==409
