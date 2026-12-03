import json
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from tests.test_unified_auth import api, login
from services.monitoring.models import Device, CheckResult, ApiUser
from shared.data_access import DataQuery
from services.monitoring.ai_data import execute_query, render_query


def test_reads_beyond_sample_and_inactive_device_without_writing(api):
    with Session(api.test_engine) as session:
        session.add_all(Device(name=f'Web {i}', host=f'web{i}.example', service_type='https',
                               enabled=False, authorized=False) for i in range(65))
        session.commit()
        result = execute_query(session, DataQuery(resource='devices', search='Web 64'), 'operator')
        assert result['total'] == 1
        assert result['records'][0]['name'] == 'Web 64'
        assert result['records'][0]['host'] == 'web64.example'
        assert result['records'][0]['authorized'] is False
        assert session.scalar(select(func.count()).select_from(Device)) == 65
        assert not session.new and not session.dirty and not session.deleted


def test_pagination_counts_and_grouping_cover_entire_matching_set(api):
    with Session(api.test_engine) as session:
        session.add_all(Device(name=f'Web {i}', host='web.example', service_type='https') for i in range(65))
        session.commit()
        first = execute_query(session, DataQuery(resource='devices'), 'operator')
        second = execute_query(session, DataQuery(resource='devices', before_id=first['next_before_id']), 'operator')
        assert first['total'] == second['total'] == 65
        assert len(first['records']) == 50 and len(second['records']) == 15
        assert not ({r['id'] for r in first['records']} & {r['id'] for r in second['records']})
        grouped = execute_query(session, DataQuery(resource='devices', group_by='service_type'), 'operator')
        assert grouped['groups'] == [{'service_type': 'https', 'count': 65}]
        assert '50/65' in render_query(first)


def test_device_name_filter_joins_checks_and_timezone_is_explicit(api):
    with Session(api.test_engine) as session:
        device = Device(name='Portal', host='portal.example', service_type='https')
        session.add(device)
        session.flush()
        session.add(CheckResult(device_id=device.id, ok=False, error_code='DNS_RESOLUTION_FAILED',
                                checked_at=datetime(2026, 12, 3, 14, tzinfo=timezone.utc)))
        session.commit()
        result = execute_query(session, DataQuery(resource='checks', search='Portal',
                               since='2026-12-03T20:00:00+07:00'), 'operator')
        assert result['total'] == 1
        assert result['records'][0]['error_code'] == 'DNS_RESOLUTION_FAILED'
        assert '21:00:00' in render_query(result)


def test_admin_metadata_excludes_credentials_and_operator_cannot_read_it(api):
    login(api)
    with Session(api.test_engine) as session:
        for resource in ('users', 'audit', 'settings'):
            with pytest.raises(HTTPException) as exc:
                execute_query(session, DataQuery(resource=resource), 'operator')
            assert exc.value.status_code == 403
        result = execute_query(session, DataQuery(resource='users'), 'admin')
        assert result['records'][0]['username'] == 'admin'
        encoded = json.dumps(result)
        assert 'password' not in encoded and 'token' not in encoded
        assert session.scalar(select(ApiUser.password_hash)) not in encoded


@pytest.mark.parametrize('payload', [
    {'resource': 'user_sessions'}, {'resource': 'devices', 'sql': 'DELETE FROM devices'},
    {'resource': 'devices', 'limit': 51}, {'resource': 'devices', 'group_by': 'password_hash'},
    {'resource': 'checks', 'since': '2026-12-03T14:00:00'},
    {'resource': 'checks', 'since': '2026-12-04T00:00:00Z', 'until': '2026-12-03T00:00:00Z'},
])
def test_rejects_unsafe_or_ambiguous_queries(payload):
    with pytest.raises(ValidationError):
        DataQuery.model_validate(payload)


def test_unknown_filters_are_rejected_instead_of_silently_ignored(api):
    with Session(api.test_engine) as session:
        with pytest.raises(HTTPException) as exc:
            execute_query(session, DataQuery(resource='users', service_type='https'), 'admin')
        assert exc.value.status_code == 422


def test_secret_url_components_and_diagnostic_payload_are_filtered(api):
    from services.monitoring.ai_data import safe_value
    value = safe_value({'host': 'https://alice:secret@portal.example/?token=abc&view=public',
                        'token': 'do-not-export', 'detail': 'Authorization: Bearer abcdefghijklmnop'})
    encoded = json.dumps(value)
    assert 'alice' not in encoded and 'secret' not in encoded and 'do-not-export' not in encoded
    assert 'abcdefghijklmnop' not in encoded and 'token=abc' not in encoded
    assert 'portal.example' in encoded


def test_chat_lists_real_names_across_scope_without_gateway_or_probes(api, monkeypatch):
    auth = login(api)
    with Session(api.test_engine) as session:
        session.add(Device(name='Cổng khách hàng', host='portal.example', service_type='https', enabled=False))
        session.commit()
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN', raising=False)
    response = api.post('/api/v2/chat', json={'question':'các thiết bị đang quản trị tên gì'},
                        headers={'x-csrf-token':auth['csrf_token']})
    assert 'Cổng khách hàng' in response.text and 'portal.example' in response.text
    assert 'monitoring.data' in response.text
    assert 'event: error' not in response.text
    assert 'ping_host' not in response.text and 'check_port' not in response.text


def test_read_endpoint_requires_authenticated_role_and_csrf(api):
    assert api.post('/api/v2/ai/data/query', json={'resource':'devices'}).status_code == 401
    auth = login(api)
    assert api.post('/api/v2/ai/data/query', json={'resource':'devices'}).status_code == 403
    headers = {'x-csrf-token':auth['csrf_token']}
    assert api.post('/api/v2/ai/data/query', json={'resource':'users'}, headers=headers).status_code == 200
    assert api.post('/api/v2/ai/data/query', json={'resource':'users', 'requester_role':'admin'}, headers=headers).status_code == 422


def test_model_plan_is_executed_with_server_identity_and_exact_filters(api, monkeypatch):
    from services.monitoring import ai_reader
    from shared.data_access import DataPlan
    auth = login(api)
    with Session(api.test_engine) as session:
        session.add_all([Device(name='Secure Portal', host='secure.example', service_type='https'),
                         Device(name='Plain HTTP', host='plain.example', service_type='http')])
        session.commit()
    async def plan(data, role):
        assert role == 'admin'
        return DataPlan(queries=[DataQuery(resource='devices', service_type='https', fields=['name','host'])])
    monkeypatch.setattr(ai_reader, 'request_data_plan', plan)
    response = api.post('/api/v2/chat', json={'question':'Liệt kê tên và địa chỉ thiết bị HTTPS'},
                        headers={'x-csrf-token':auth['csrf_token']})
    assert 'Secure Portal' in response.text and 'secure.example' in response.text
    assert 'Plain HTTP' not in response.text
    assert '"status":"ok"' in response.text


def test_operator_cannot_escalate_by_proposing_an_admin_resource(api, monkeypatch):
    from services.monitoring import ai_reader
    from shared.data_access import DataPlan
    auth = login(api)
    headers = {'x-csrf-token':auth['csrf_token']}
    api.post('/api/v2/users', json={'username':'ops','password':'operator-test-password','role':'operator'}, headers=headers)
    api.post('/api/v2/auth/logout', headers=headers)
    auth = api.post('/api/v2/auth/login', json={'username':'ops','password':'operator-test-password'}).json()
    async def plan(data, role):
        assert role == 'operator'
        return DataPlan(queries=[DataQuery(resource='users', role='admin')])
    monkeypatch.setattr(ai_reader, 'request_data_plan', plan)
    response = api.post('/api/v2/chat', json={'question':'Danh sách tài khoản admin'},
                        headers={'x-csrf-token':auth['csrf_token']})
    assert 'AI_DATA_FORBIDDEN' in response.text
    assert 'password_hash' not in response.text and 'event: error' in response.text
    assert '"username":"admin"' not in response.text


def test_notification_and_diagnostic_reads_do_not_export_untrusted_payloads(api):
    from services.monitoring.models import Incident, Notification, DiagnosticResult
    with Session(api.test_engine) as session:
        device = Device(name='Portal', host='portal.example', service_type='https')
        session.add(device)
        session.flush()
        incident = Incident(device_id=device.id, summary='DNS failed')
        session.add(incident)
        session.flush()
        session.add(Notification(incident_id=incident.id, event='opened', channel='telegram', status='failed'))
        session.add(DiagnosticResult(device_id=device.id, actor='ops', protocol='https', source='test',
            result={'ok':False, 'data':{'error_code':'DNS_RESOLUTION_FAILED', 'raw_log':'do-not-export', 'token':'secret'}}))
        session.commit()
        notifications = execute_query(session, DataQuery(resource='notifications', search='Portal', incident_id=incident.id), 'operator')
        assert notifications['total'] == 1
        diagnostics = execute_query(session, DataQuery(resource='diagnostics', protocol='https'), 'operator')
        assert diagnostics['records'][0]['result']['data']['error_code'] == 'DNS_RESOLUTION_FAILED'
        assert 'do-not-export' not in json.dumps(diagnostics) and 'secret' not in json.dumps(diagnostics)


def test_latency_statistics_are_computed_over_all_matching_checks(api):
    with Session(api.test_engine) as session:
        device = Device(name='Portal', host='portal.example', service_type='https')
        session.add(device)
        session.flush()
        session.add_all(CheckResult(device_id=device.id, ok=True, latency_ms=i) for i in range(60))
        session.add(CheckResult(device_id=device.id, ok=False))
        session.commit()
        result = execute_query(session, DataQuery(resource='checks', aggregate='stats'), 'operator')
        assert result['total'] == 61
        assert result['stats'] == {'field':'latency_ms', 'samples':60, 'min':0.0, 'max':59.0, 'average':29.5}
        assert '29.5' in render_query(result)


def test_failed_stored_data_plan_does_not_turn_into_live_network_diagnostics(api, monkeypatch):
    from services.monitoring import ai_reader
    auth = login(api)
    async def invalid_plan(data, role):
        raise ValueError('bad model plan')
    monkeypatch.setattr(ai_reader, 'request_data_plan', invalid_plan)
    response = api.post('/api/v2/chat', json={'question':'Show stored ping history'},
                        headers={'x-csrf-token':auth['csrf_token']})
    assert 'AI_DATA_PLAN_UNAVAILABLE' in response.text
    assert 'AGENT_UNAVAILABLE' not in response.text and 'tool_start' not in response.text


def test_capability_catalog_handles_multi_keyword_questions(api):
    with Session(api.test_engine) as session:
        result = execute_query(session, DataQuery(resource='knowledge', search='HTTPS TCP DNS diagnosis checks'), 'operator')
    assert result['records'] and result['records'][0]['id'] == 4
    assert result['search_mode'] == 'keywords'
