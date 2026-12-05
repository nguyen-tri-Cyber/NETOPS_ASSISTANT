"""Test-only fixtures. Never seed the running product database."""
import asyncio
from datetime import timedelta
from sqlalchemy import select
from tests.test_discovery import setup
from services.monitoring.models import Device, InventoryAsset, DiscoveryScope, CheckResult, utcnow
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
