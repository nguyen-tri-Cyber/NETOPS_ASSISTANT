"""Admin-managed public website permissions persist and apply to every probe path."""
import asyncio
import ipaddress
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from services.monitoring.db import Base, make_session_factory
from services.monitoring.main import create_app
from services.monitoring.probe import ProbeResult
from services.monitoring.worker import run_once


@pytest.fixture
def web_api(monkeypatch):
    monkeypatch.setenv('MONITOR_ADMIN_TOKEN', 'website-admin-test')
    monkeypatch.setenv('MONITOR_OPERATOR_TOKEN', 'website-operator-test')
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'website-viewer-test')
    monkeypatch.delenv('MONITOR_ALLOWED_HOSTS', raising=False)
    monkeypatch.setenv('ALLOWED_NETWORKS', '127.0.0.1/32')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address('93.184.215.14')])
    connect = Mock(return_value=ProbeResult(True, latency_ms=12, http_status=200))
    monkeypatch.setattr('services.monitoring.probe._http_or_tls', connect)
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as client:
        yield client, engine, connect
    engine.dispose()


def auth(role='admin'):
    return {'Authorization': f'Bearer website-{role}-test'}


def website(**changes):
    return {'name': 'New website', 'host': 'new.example', 'service_type': 'https',
            'target_scope': 'public_web', 'port': 443, 'authorized': True, **changes}


def test_admin_create_worker_edit_revoke_and_delete_without_env(web_api):
    client, engine, connect = web_api
    created = client.post('/api/v2/devices', json=website(), headers=auth())
    assert created.status_code == 201
    row = created.json()
    assert row['target_scope'] == 'public_web'
    did = row['id']
    sessions = make_session_factory(engine)
    assert asyncio.run(run_once(sessions))
    checks = client.get(f'/api/v2/devices/{did}/checks', headers=auth()).json()
    assert checks[0]['ok'] and checks[0]['http_status'] == 200
    edited = client.put(f'/api/v2/devices/{did}', json=website(host='changed.example'), headers=auth())
    assert edited.status_code == 200 and edited.json()['host'] == 'changed.example'
    assert edited.json()['status'] == 'unknown' and edited.json()['next_check_at'] is None
    assert asyncio.run(run_once(sessions))
    measured = client.post(f'/api/v2/devices/{did}/check', headers=auth('operator'))
    assert measured.json()['ok']
    assert connect.call_args.args[0] == 'changed.example'
    client.put(f'/api/v2/devices/{did}', json=website(authorized=False), headers=auth()).raise_for_status()
    connect.reset_mock()
    assert client.post(f'/api/v2/devices/{did}/check', headers=auth()).status_code == 403
    assert asyncio.run(run_once(sessions)) == []
    connect.assert_not_called()
    assert client.delete(f'/api/v2/devices/{did}', headers=auth()).status_code == 204


@pytest.mark.parametrize('role', ['operator', 'viewer'])
def test_only_admin_can_grant_public_scope(web_api, role):
    client, _, _ = web_api
    assert client.post('/api/v2/devices', json=website(), headers=auth(role)).status_code == 403
    did = client.post('/api/v2/devices', json=website(), headers=auth()).json()['id']
    assert client.put(f'/api/v2/devices/{did}', json=website(), headers=auth(role)).status_code == 403


def test_blocked_public_dns_is_visible_and_worker_keeps_target_enabled(web_api, monkeypatch):
    client, engine, connect = web_api
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses',
                        lambda host: [ipaddress.ip_address('127.0.0.1')])
    did = client.post('/api/v2/devices', json=website(), headers=auth()).json()['id']
    assert asyncio.run(run_once(make_session_factory(engine)))
    assert client.get(f'/api/v2/devices/{did}', headers=auth()).json()['enabled']
    checks = client.get(f'/api/v2/devices/{did}/checks', headers=auth()).json()
    assert checks[0]['error_code'] == 'TARGET_REJECTED' and checks[0]['detail']
    measured = client.post(f'/api/v2/devices/{did}/check', headers=auth())
    assert measured.status_code == 200 and measured.json()['error_code'] == 'TARGET_REJECTED'
    connect.assert_not_called()


def test_diagnostics_use_stored_scope_and_reject_protocol_expansion(web_api):
    client, _, connect = web_api
    did = client.post('/api/v2/devices', json=website(), headers=auth()).json()['id']
    result = client.post(f'/api/v2/devices/{did}/diagnostics', json={'protocol': 'https'}, headers=auth('operator'))
    assert result.status_code == 200 and result.json()['result']['ok']
    connect.reset_mock()
    blocked = client.post(f'/api/v2/devices/{did}/diagnostics', json={'protocol': 'tcp', 'port': 22}, headers=auth('operator'))
    assert blocked.status_code == 422
    connect.assert_not_called()


def test_public_scope_rejects_non_web_protocol_at_save(web_api):
    client, _, _ = web_api
    result = client.post('/api/v2/devices', json=website(service_type='tcp'), headers=auth())
    assert result.status_code == 422


def test_unresolvable_dns_has_history_and_keeps_monitoring_enabled(web_api, monkeypatch):
    import socket
    client, engine, connect = web_api
    def missing(host):
        raise socket.gaierror('not found')
    monkeypatch.setattr('services.monitoring.probe.resolve_host_addresses', missing)
    did = client.post('/api/v2/devices', json=website(), headers=auth()).json()['id']
    assert asyncio.run(run_once(make_session_factory(engine)))
    checks = client.get(f'/api/v2/devices/{did}/checks', headers=auth()).json()
    assert checks[0]['error_code'] == 'DNS_RESOLUTION_FAILED'
    assert client.get(f'/api/v2/devices/{did}', headers=auth()).json()['enabled']
    connect.assert_not_called()
