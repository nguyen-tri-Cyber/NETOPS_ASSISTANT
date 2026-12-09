import asyncio
from datetime import timedelta
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select

from services.monitoring.db import Base, make_session_factory
from services.monitoring.main import create_app
from services.monitoring.models import AuditLog, CheckResult, Device, Incident, Notification, utcnow


def setup_api(monkeypatch, tmp_path):
    monkeypatch.setenv('MONITOR_ADMIN_TOKEN', 'ops-test')
    engine = create_engine('sqlite:///' + str(tmp_path / 'ops.db'), connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    return TestClient(create_app(engine)), engine, {'Authorization': 'Bearer ops-test'}


@pytest.fixture
def fixed_rate_limit_window(monkeypatch):
    monkeypatch.setattr('services.monitoring.rate_limit.time', SimpleNamespace(time=lambda: 1800000010))


def test_measurement_freshness_respects_identity_schedule_and_scope(monkeypatch, tmp_path):
    api, engine, _ = setup_api(monkeypatch, tmp_path)
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'ops-viewer')
    headers = {'Authorization': 'Bearer ops-viewer'}
    now = utcnow()
    with make_session_factory(engine)() as session:
        def device(name, **fields):
            defaults = {'host': '127.0.0.1', 'service_type': 'icmp', 'authorized': True,
                        'created_at': now - timedelta(hours=1)}
            return Device(name=name, **(defaults | fields))

        current = device('recent failure')
        older = device('old measure')
        slow = device('long interval', interval_seconds=300)
        pending = device('new identity', host='127.0.0.2',
                         identity_revision=2, identity_changed_at=now - timedelta(seconds=30))
        missing = device('no samples')
        website = device('public service', service_type='https', target_category='services')
        session.add_all([current, older, slow, pending, missing, website, device('disabled', enabled=False),
                         device('unauthorized', authorized=False), device('blocked', identity_blocked=True)])
        session.flush()
        for row, age, revision in [(current, 20, 1), (older, 240, 1), (slow, 240, 1), (pending, 5, 1)]:
            session.add(CheckResult(device_id=row.id, target_host=row.host, identity_revision=revision,
                                    checked_at=now - timedelta(seconds=age), ok=False))
        session.commit()

    path = '/api/v2/operations/freshness'
    assert api.get(path).status_code == 401
    response = api.get(path + '?target_category=infrastructure', headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert {key: result[key] for key in ('monitored', 'fresh', 'awaiting', 'overdue')} == {
        'monitored': 5, 'fresh': 2, 'awaiting': 1, 'overdue': 2}
    rows = {row['name']: row for row in result['overdue_targets']}
    assert set(rows) == {'old measure', 'no samples'}
    assert rows['old measure']['last_checked_at'] and rows['old measure']['overdue_after_seconds'] == 180
    assert rows['no samples']['last_checked_at'] is None
    assert api.get(path + '?target_category=services', headers=headers).json()['overdue'] == 1


def test_limit_shared_across_app_instances(monkeypatch, tmp_path, fixed_rate_limit_window):
    first, engine, headers = setup_api(monkeypatch, tmp_path)
    second = TestClient(create_app(engine))
    monkeypatch.setenv('MONITOR_RATE_LIMIT_PER_MINUTE', '2')
    assert first.get('/api/v2/devices', headers=headers).status_code == 200
    assert second.get('/api/v2/devices', headers=headers).status_code == 200
    result = first.get('/api/v2/devices', headers=headers)
    assert result.status_code == 429
    assert int(result.headers['retry-after']) > 0


def test_login_limit_shared_across_app_instances(monkeypatch, tmp_path, fixed_rate_limit_window):
    first, engine, _ = setup_api(monkeypatch, tmp_path)
    second = TestClient(create_app(engine))
    monkeypatch.setenv('NETOPS_ADMIN_USERNAME', 'opsadmin')
    monkeypatch.setenv('NETOPS_ADMIN_PASSWORD', 'local-test-password')
    for i in range(10):
        assert (first if i % 2 else second).post('/api/v2/auth/login', json={
            'username': 'opsadmin', 'password': 'incorrect'}).status_code == 401
    assert second.post('/api/v2/auth/login', json={
        'username': 'opsadmin', 'password': 'incorrect'}).status_code == 429


def test_history_cursor_reaches_records_beyond_500(monkeypatch, tmp_path):
    api, engine, headers = setup_api(monkeypatch, tmp_path)
    sessions = make_session_factory(engine)
    with sessions() as session:
        session.add_all(AuditLog(actor='test', action='test', object_type='test', detail={}) for _ in range(507))
        session.commit()
    page1 = api.get('/api/v2/audit?limit=500', headers=headers).json()
    page2 = api.get('/api/v2/audit?limit=500&before_id=' + str(page1[-1]['id']), headers=headers).json()
    assert len(page1) == 500 and len(page2) == 7
    assert not {x['id'] for x in page1} & {x['id'] for x in page2}
    assert api.get('/api/v2/audit?before_id=-1', headers=headers).status_code == 422


def test_unauthorized_requests_are_limited_across_apps(monkeypatch, tmp_path, fixed_rate_limit_window):
    first, engine, _ = setup_api(monkeypatch, tmp_path)
    second = TestClient(create_app(engine))
    for i in range(30):
        assert (first if i % 2 else second).get('/api/v2/devices').status_code == 401
    assert first.get('/api/v2/devices').status_code == 429


def test_telegram_settings_reject_viewer_and_invalid_targets(monkeypatch, tmp_path):
    api, _, headers = setup_api(monkeypatch, tmp_path)
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'viewer-ops')
    assert api.get('/api/v2/settings/telegram', headers={'Authorization': 'Bearer viewer-ops'}).status_code == 403
    assert api.put('/api/v2/settings/telegram', headers=headers,
        json={'enabled': True, 'chat_ids': ['https://unexpected.example']}).status_code == 422


def test_history_timestamps_explicitly_identify_utc(monkeypatch, tmp_path):
    api, engine, headers = setup_api(monkeypatch, tmp_path)
    with make_session_factory(engine)() as session:
        device = Device(name='clock', host='127.0.0.1', service_type='tcp')
        session.add(device)
        session.flush()
        session.add(CheckResult(device_id=device.id, ok=True, latency_ms=1))
        session.commit()
        device_id = device.id
    measured = api.get(f'/api/v2/devices/{device_id}/checks', headers=headers).json()[0]['checked_at']
    assert measured.endswith(('+00:00', 'Z'))


def test_notification_partial_delivery_backoff_and_manual_retry(monkeypatch, tmp_path):
    from services.monitoring.notify import send_pending
    api, engine, headers = setup_api(monkeypatch, tmp_path)
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', 'unit-test-only')
    sessions = make_session_factory(engine)
    settings = api.put('/api/v2/settings/telegram', headers=headers, json={'chat_ids': ['100', '200'], 'enabled': True})
    assert settings.status_code == 200
    assert 'unit-test-only' not in settings.text
    with sessions() as session:
        d = Device(name='test', host='127.0.0.1', service_type='tcp', authorized=True)
        session.add(d)
        session.flush()
        i = Incident(device_id=d.id, summary='test')
        session.add(i)
        session.flush()
        n = Notification(incident_id=i.id, event='opened', channel='telegram')
        session.add(n)
        session.commit()
        nid = n.id
    seen = []
    failing = True

    def respond(request):
        import json
        target = json.loads(request.content)['chat_id']
        seen.append(target)
        return httpx.Response(503 if target == '200' and failing else 200, json={'ok': not (target == '200' and failing)})

    async def run():
        nonlocal failing
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            assert await send_pending(sessions, client) == 0
            assert await send_pending(sessions, client) == 0
            assert seen == ['100', '200']
            retry = api.post(f'/api/v2/notifications/{nid}/retry', headers=headers)
            assert retry.status_code == 200
            failing = False
            assert await send_pending(sessions, client) == 1
            assert seen == ['100', '200', '200']
    asyncio.run(run())
    assert api.post(f'/api/v2/notifications/{nid}/retry', headers=headers).status_code == 409
    with sessions() as session:
        assert session.get(Notification, nid).status == 'sent'
        assert session.scalar(select(AuditLog).where(AuditLog.action == 'notification.retry'))


def test_retention_dry_run_preserves_live_evidence(monkeypatch, tmp_path):
    from services.monitoring.retention import prune
    _, engine, _ = setup_api(monkeypatch, tmp_path)
    sessions = make_session_factory(engine)
    with sessions() as session:
        d = Device(name='retain', host='127.0.0.1', service_type='tcp')
        session.add(d)
        session.flush()
        session.add_all([CheckResult(device_id=d.id, ok=False, checked_at=utcnow() - timedelta(days=100)),
                         CheckResult(device_id=d.id, ok=True)])
        session.add(Incident(device_id=d.id, summary='open', opened_at=utcnow() - timedelta(days=100)))
        session.commit()
    report = prune(sessions, apply=False)
    assert report['check_results'] == 1
    with sessions() as session:
        assert len(session.scalars(select(CheckResult)).all()) == 2
    prune(sessions, apply=True)
    with sessions() as session:
        assert len(session.scalars(select(CheckResult)).all()) == 1
        assert session.scalar(select(Incident)).recovered_at is None
