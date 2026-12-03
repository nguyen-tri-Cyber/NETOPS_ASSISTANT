"""Business classification is independent of connection permissions and probes."""
import pytest
import json
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool
from services.monitoring.db import Base, make_session_factory
from services.monitoring.main import create_app
from services.monitoring.models import Device, CheckResult, Incident, Notification
from services.monitoring.repository import save_check
from services.monitoring.probe import ProbeResult
from services.monitoring.schemas import DeviceInput
from services.monitoring.ai_data import execute_query
from services.monitoring.evidence import device_evidence
from services.monitoring.notify import format_notification_text
from shared.data_access import DataQuery


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv('MONITOR_ADMIN_TOKEN', 'target-admin-token')
    monkeypatch.setenv('MONITOR_OPERATOR_TOKEN', 'target-operator-token')
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'target-viewer-token')
    monkeypatch.setenv('MONITOR_MODE', 'production')
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as client:
        yield client, make_session_factory(engine)
    engine.dispose()


AUTH = {'Authorization':'Bearer target-admin-token'}


def payload(**kwargs):
    return dict(name='Managed target', host='127.0.0.1', service_type='https',
                target_scope='network', authorized=True, **kwargs)


def test_api_classification_is_not_scope_and_old_update_preserves_it(api):
    client, sessions = api
    body = payload(target_category='infrastructure', target_kind='router')
    row = client.post('/api/v2/devices', headers=AUTH, json=body)
    assert row.status_code == 201, row.text
    did = row.json()['id']
    assert row.json()['target_kind'] == 'router'
    old = payload()
    updated = client.put(f'/api/v2/devices/{did}', headers=AUTH, json=old)
    assert updated.status_code == 200
    assert updated.json()['target_kind'] == 'router'
    assert updated.json()['target_category'] == 'infrastructure'
    assert client.get('/api/v2/devices?target_category=services', headers=AUTH).json() == []
    assert len(client.get('/api/v2/devices?target_kind=router', headers=AUTH).json()) == 1
    invalid = dict(body, target_category='services')
    assert client.put(f'/api/v2/devices/{did}', headers=AUTH, json=invalid).status_code == 422
    assert client.get('/api/v2/devices?target_kind=typo', headers=AUTH).status_code == 422
    assert client.post('/api/v2/devices', headers={'Authorization':'Bearer target-viewer-token'}, json=body).status_code == 403


@pytest.mark.parametrize('protocol,kind,category', [
    ('https','website','services'), ('http','website','services'), ('dns','dns','services'),
    ('tls','tls','services'), ('tcp','other_service','services'), ('icmp','network_device','infrastructure')])
def test_legacy_inputs_infer_conservatively_without_scope(protocol, kind, category):
    data = DeviceInput(name='Legacy', host='127.0.0.1', service_type=protocol, port=443)
    assert data.target_kind == kind and data.target_category == category


def test_shared_monitoring_incidents_notifications_and_ai_keep_classification(api):
    client, sessions = api
    r = client.post('/api/v2/devices', headers=AUTH,
                    json=payload(target_category='services', target_kind='api'))
    assert r.status_code == 201, r.text
    did = r.json()['id']
    with sessions() as session:
        device = session.get(Device, did)
        for _ in range(3):
            save_check(session, device, ProbeResult(False, error_code='TIMEOUT'))
        incident = session.scalar(select(Incident))
        note = Notification(incident_id=incident.id, event='opened', channel='telegram')
        session.add(note)
        session.commit()
        text = format_notification_text(session, note, incident, device)
        assert 'Dịch vụ &amp; Website' in text and 'API' in text and 'HTTPS' in text
        evidence = device_evidence(session, did)
        assert evidence['target_kind'] == 'api'
        checks = execute_query(session, DataQuery(resource='checks', target_category='services', target_kind='api'), 'admin')
        assert checks['total'] == 3
        assert execute_query(session, DataQuery(resource='devices', target_category='infrastructure'), 'admin')['total'] == 0
    assert len(client.get('/api/v2/incidents?target_kind=api', headers=AUTH).json()) == 1
    assert client.get('/api/v2/incidents?target_category=infrastructure', headers=AUTH).json() == []
    assert len(client.get('/api/v2/notifications?target_kind=api', headers=AUTH).json()) == 1
    assert client.get('/api/v2/notifications?target_kind=router', headers=AUTH).json() == []
    with sessions() as session:
        device = session.get(Device, did)
        save_check(session, device, ProbeResult(True, latency_ms=1, http_status=200))
        save_check(session, device, ProbeResult(True, latency_ms=1, http_status=200))
        assert session.scalar(select(Incident)).recovered_at is not None
        assert len(session.scalars(select(CheckResult)).all()) == 5


@pytest.mark.parametrize('category,kind', [('infrastructure',k) for k in
    ('router','switch','firewall','server','vm','network_device')] + [('services',k) for k in
    ('website','api','database','dns','ssh','tls','other_service')])
def test_all_business_types_keep_protocol_scope_and_permissions_independent(api, category, kind):
    client, _ = api
    body = payload(target_category=category, target_kind=kind, enabled=False)
    response = client.post('/api/v2/devices', headers=AUTH, json=body)
    assert response.status_code == 201, response.text
    row = response.json()
    assert row['target_kind'] == kind and row['service_type'] == 'https'
    assert row['target_scope'] == 'network' and row['enabled'] is False
    assert client.post(f"/api/v2/devices/{row['id']}/check", headers=AUTH).status_code == 403
    assert client.delete(f"/api/v2/devices/{row['id']}", headers=AUTH).status_code == 204


def test_chat_and_mcp_context_have_classification_and_scope(api):
    from services.monitoring.intelligence import context_for
    from shared.product_contracts import ProductChatInput
    from services.monitoring.ai_reader import quick_plan
    client, sessions = api
    for name, category, kind in [('Edge','infrastructure','router'), ('Web','services','api')]:
        client.post('/api/v2/devices', headers=AUTH, json=dict(payload(target_category=category, target_kind=kind), name=name)).raise_for_status()
    with sessions() as session:
        context = context_for(session, ProductChatInput(question='Phân tích tình trạng hiện tại', target_category='infrastructure'))
        assert context['evidence']['inventory_total'] == 1
        assert context['evidence']['devices'][0]['target_kind'] == 'router'
        groups = execute_query(session, DataQuery(resource='devices', group_by='target_category'), 'admin')['groups']
        assert {r['target_category']:r['count'] for r in groups} == {'infrastructure':1,'services':1}
    for question, expected in [('liệt kê router','router'), ('các website','website'), ('bao nhiêu máy ảo','vm')]:
        assert quick_plan(question).queries[0].target_kind == expected
    assert quick_plan('router ở phòng B') is None
    chat = client.post('/api/v2/chat', headers=AUTH, json={'question':'thiết bị nào đang dùng dịch vụ https', 'target_category':'infrastructure'})
    assert chat.status_code == 200
    assert 'Edge' in chat.text and '"name": "Web"' not in chat.text
    server_count = client.post('/api/v2/chat', headers=AUTH, json={'question':'bao nhiêu máy chủ'})
    reads = [json.loads(line[6:]) for line in server_count.text.splitlines() if line.startswith('data: ')]
    result = next(f['data'] for f in reads if f.get('name') == 'query_data')
    assert result['query']['target_kind'] == 'server' and result['total'] == 0
    service_count = client.post('/api/v2/chat', headers=AUTH, json={'question':'bao nhiêu dịch vụ'})
    reads = [json.loads(line[6:]) for line in service_count.text.splitlines() if line.startswith('data: ')]
    result = next(f['data'] for f in reads if f.get('name') == 'query_data')
    assert result['query']['target_category'] == 'services' and result['total'] == 1


def test_migration_backfills_actual_legacy_columns_without_touching_evidence(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text, inspect
    from sqlalchemy.orm import Session
    url = 'sqlite:///' + str(tmp_path / 'legacy-classification.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL', url)
    config = Config('alembic.ini')
    command.upgrade(config, '0005_device_scope')
    engine = create_engine(url)
    with Session(engine) as session:
        for i, (protocol, scope) in enumerate([('https','network'), ('https','public_web'), ('tcp','network'), ('icmp','network')]):
            row = Device(name=f'Legacy {i}',host='127.0.0.1',service_type=protocol,target_scope=scope,authorized=True)
            session.add(row)
            session.flush()
            session.add(CheckResult(device_id=row.id,ok=True,latency_ms=12.5))
        session.commit()
    # 0001 uses current metadata, so explicitly reproduce the actual deployed schema.
    with engine.begin() as connection:
        for column in ('target_kind','target_category'):
            connection.execute(text('DROP INDEX ix_devices_' + column))
            connection.execute(text('ALTER TABLE devices DROP COLUMN ' + column))
    assert 'target_kind' not in {c['name'] for c in inspect(engine).get_columns('devices')}
    command.upgrade(config, 'head')
    with Session(engine) as session:
        rows = session.scalars(select(Device).order_by(Device.id)).all()
        assert [(r.target_category,r.target_kind) for r in rows] == [
            ('services','website'),('services','website'),('services','other_service'),('infrastructure','network_device')]
        assert [r.target_scope for r in rows] == ['network','public_web','network','network']
        assert all(r.authorized for r in rows)
        assert len(session.scalars(select(CheckResult)).all()) == 4
    engine.dispose()
