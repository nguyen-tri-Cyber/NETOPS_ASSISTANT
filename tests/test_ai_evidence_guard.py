import asyncio
import json
from datetime import datetime

import pytest
from shared.contracts import ToolResult
from tests.test_unified_auth import api


def evidence():
    return {'scope': 'device', 'selected_device': {
        'device_id': 17, 'alias': 'device-17', 'service_type': 'https', 'measured_status': 'offline',
        'checks': [{'id': 42, 'at': '2026-12-03T14:05:03+00:00', 'ok': False,
                    'error_code': 'DNS_RESOLUTION_FAILED', 'latency_ms': None, 'http_status': None}],
        'incidents': []}, 'incident': {'id': 5, 'device_id': 17, 'severity': 'critical',
        'opened_at': '2026-12-03T14:03:00+00:00', 'recovered_at': None}}


def test_utc_and_vietnam_time_do_not_depend_on_host_timezone():
    from shared.timestamps import utc_iso, vietnam_time
    assert utc_iso(datetime(2026, 12, 3, 14, 3)) == '2026-12-03T14:03:00+00:00'
    assert '21:03:00' in vietnam_time('2026-12-03T14:03:00+00:00')
    assert 'UTC+7' in vietnam_time('2026-12-03T14:03:00+00:00')
    assert vietnam_time('not-a-date') == 'chưa rõ thời điểm'


def test_safe_error_keeps_controlled_reason_without_private_exception():
    from services.agent.product import safe_tool_result
    result = safe_tool_result(ToolResult(name='dns_lookup', ok=False, simulated=False,
        data={'error_code': 'DNS_RESOLUTION_FAILED', 'error_kind': 'measurement',
              'measured_at': '2026-12-03T14:03:00+00:00', 'host': 'secret.internal'},
        error='secret.internal 10.0.0.1 Bearer private-token'))
    assert result.data['error_code'] == 'DNS_RESOLUTION_FAILED'
    assert result.data['error_kind'] == 'measurement'
    assert 'address_count' not in result.data
    assert not any(value in result.model_dump_json() for value in ['secret.internal', '10.0.0.1', 'private-token'])


def test_mcp_dns_failure_retains_reason_and_time(monkeypatch):
    import socket
    from services.mcp_tools import tools
    from services.mcp_tools.server import _contract_result
    from services.mcp_tools.config import Settings
    def fail(_host):
        raise socket.gaierror(socket.EAI_AGAIN, 'sensitive-domain.internal')
    monkeypatch.setattr(tools, 'resolve_host_addresses', fail)
    raw = asyncio.run(_contract_result('dns_lookup', tools.dns_lookup_impl('example.org', Settings.from_env())))
    result = ToolResult.model_validate(raw.structured_content)
    assert not result.ok
    assert result.data['error_code'] == 'DNS_RESOLUTION_FAILED'
    assert result.data['error_kind'] == 'measurement'
    assert result.data['measured_at'].endswith('+00:00')
    assert result.data['dns_reason'] == 'EAI_AGAIN'
    assert 'sensitive-domain' not in result.model_dump_json()


def test_grounded_answer_cannot_introduce_claims_or_hide_latest_failure():
    from services.agent.grounding import build_grounding, render_grounded_answer
    grounding = build_grounding(evidence(), [])
    answer = render_grounded_answer(json.dumps({'observations': ['check-42'], 'next_steps': ['dns']}), grounding)
    assert 'HTTPS thất bại' in answer and 'Sự cố #5' in answer
    assert '21:05:03' in grounding['observations']['check-42']
    assert '21:03:00' in grounding['observations']['incident-5']
    assert 'DNS_RESOLUTION_FAILED' in grounding['observations']['check-42']
    assert 'mất kết nối hoàn toàn' not in answer
    with pytest.raises(ValueError):
        render_grounded_answer('{"observations":["made-up"],"next_steps":[]}', grounding)
    with pytest.raises(ValueError):
        render_grounded_answer('{"observations":[],"next_steps":[],"root_cause":"firewall hỏng"}', grounding)
    # Even an empty selection must retain mandatory current evidence.
    answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    assert 'HTTPS thất bại' in answer


def test_tool_execution_failure_is_not_presented_as_target_failure():
    from services.agent.grounding import build_grounding, render_grounded_answer
    result = ToolResult(name='dns_lookup', ok=False, simulated=False,
                        data={'error_code': 'MCP_CONNECTION_ERROR', 'error_kind': 'execution'})
    grounding = build_grounding({}, [result])
    text = render_grounded_answer('{"observations":["tool-1"],"next_steps":[]}', grounding)
    assert 'chưa thực thi được' in text
    assert 'MCP_CONNECTION_ERROR' in grounding['observations']['tool-1']
    assert 'server ngừng hoạt động' not in text


@pytest.mark.parametrize('raw', [
    'Server chết do firewall hỏng lúc 14:03.',
    '{"observations":["check-999"],"next_steps":[]}',
    '{"observations":["check-42"],"next_steps":["disable_firewall"]}',
    'x' * 32769,
])
def test_guard_buffers_and_replaces_unsupported_answer(raw):
    from services.agent.grounding import build_grounding, guard_answer
    async def provider():
        yield {'event': 'delta', 'data': {'text': raw[:10]}}
        yield {'event': 'delta', 'data': {'text': raw[10:]}}
        yield {'event': 'usage', 'data': {'provider': 'zoho', 'input_tokens': 123}}
    async def run():
        return [chunk async for chunk in guard_answer(provider(), build_grounding(evidence(), []))]
    chunks = asyncio.run(run())
    assert any(chunk['event'] == 'notice' for chunk in chunks)
    answer = ''.join(chunk['data']['text'] for chunk in chunks if chunk['event'] == 'delta')
    assert 'firewall hỏng' not in answer and 'check-999' not in answer
    assert 'HTTPS thất bại' in answer and 'DNS' in answer
    assert '[check-' not in answer
    assert any(chunk['event'] == 'usage' and chunk['data']['input_tokens'] == 123 for chunk in chunks)


def test_provider_stream_error_remains_error_without_fake_completion():
    from services.agent.grounding import build_grounding, guard_answer
    from services.agent.llm_client import LLMGatewayError
    async def broken():
        yield {'event': 'delta', 'data': {'text': 'unverified partial'}}
        raise LLMGatewayError('LLM_INCOMPLETE_STREAM', 'interrupted')
    async def run():
        return [chunk async for chunk in guard_answer(broken(), build_grounding(evidence(), []))]
    with pytest.raises(LLMGatewayError):
        asyncio.run(run())


def test_agent_keeps_measured_evidence_when_mcp_cannot_execute(monkeypatch):
    import httpx
    from fastapi.testclient import TestClient
    from shared.contracts import PlanResponse, ToolCall
    from services.agent import product
    from services.agent.main import app
    from services.agent.mcp_client import MCPExecutionError
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN', 'test-evidence-token')
    original = httpx.AsyncClient
    monkeypatch.setattr(product.httpx, 'AsyncClient', lambda **kw: original(**kw,
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'mode': 'zoho'}))))
    async def metrics(_target):
        return None
    async def plan(_client, question, _allowed):
        assert 'DNS_RESOLUTION_FAILED' in question
        return PlanResponse(calls=[ToolCall(name='dns_lookup', arguments={'host': 'device-17'})])
    async def tool(*_args):
        raise MCPExecutionError('MCP_CONNECTION_ERROR', 'secret.internal Bearer secret-token')
    async def answer(_client, _question, results, _request, **_kwargs):
        assert results[1].data['error_code'] == 'MCP_CONNECTION_ERROR'
        assert 'secret.internal' not in results[1].model_dump_json()
        yield {'event': 'delta', 'data': {'text': '{"observations":["check-42"],"next_steps":["mcp"]}'}}
    monkeypatch.setattr(product, 'monitoring_metrics', metrics)
    monkeypatch.setattr(product, 'request_plan', plan)
    monkeypatch.setattr(product, 'execute_real_mcp_tool', tool)
    monkeypatch.setattr(product, 'stream_answer', answer)
    response = TestClient(app).post('/api/v2/chat', headers={'Authorization': 'Bearer test-evidence-token'},
        json={'question':'Phân tích sự cố', 'evidence':evidence(), 'targets':[
            {'device_id':17, 'alias':'device-17', 'host':'secret.internal', 'service_type':'https', 'port':443}]})
    assert 'event: error' not in response.text
    assert 'MCP_CONNECTION_ERROR' in response.text
    assert '"status":"ok"' in response.text
    assert 'HTTPS thất bại' in response.text and '"check-42"' in response.text
    assert 'secret.internal' not in response.text


def test_database_evidence_timestamps_include_utc_offset():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from services.monitoring.db import Base
    from services.monitoring.models import Device, CheckResult, Incident
    from services.monitoring.evidence import device_evidence
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        device = Device(name='clock-test', host='private.internal', service_type='https', authorized=True, enabled=True)
        session.add(device)
        session.flush()
        session.add(CheckResult(device_id=device.id, checked_at=datetime(2026, 12, 3, 14, 3), ok=False,
            error_code='DNS_RESOLUTION_FAILED', target_host=device.host, identity_revision=device.identity_revision))
        session.add(Incident(device_id=device.id, opened_at=datetime(2026, 12, 3, 14, 3),
                             identity_revision=device.identity_revision, severity='critical', summary='DNS'))
        session.commit()
        result = device_evidence(session, device.id)
        assert result['checks'][0]['at'].endswith('+00:00')
        assert result['checks'][0]['id'] > 0
        assert result['incidents'][0]['opened_at'].endswith('+00:00')
        assert 'private.internal' not in json.dumps(result)
    engine.dispose()


def test_legacy_diagnosis_uses_guard_and_accepts_real_zoho_provider(api, monkeypatch):
    import httpx
    from sqlalchemy.orm import Session
    from services.monitoring import main
    from services.monitoring.models import Device, CheckResult
    with Session(api.test_engine) as session:
        device = Device(name='legacy-evidence', host='private.internal', service_type='https', authorized=True, enabled=True)
        session.add(device)
        session.flush()
        device_id = device.id
        session.add(CheckResult(device_id=device.id, checked_at=datetime(2026, 12, 3, 14, 5, 3), ok=False,
            error_code='DNS_RESOLUTION_FAILED', target_host=device.host, identity_revision=device.identity_revision))
        session.commit()
    original = httpx.AsyncClient
    def respond(request):
        if request.url.path == '/health':
            return httpx.Response(200, json={'mode':'zoho'})
        assert request.url.path == '/v1/answer'
        payload = json.loads(request.content)
        assert payload['results'][0]['data']['grounding']
        return httpx.Response(200, text='event: delta\ndata: {"text":"firewall hỏng"}\n\nevent: done\ndata: {"status":"ok"}\n\n')
    monkeypatch.setattr(main.httpx, 'AsyncClient', lambda **kw: original(**kw, transport=httpx.MockTransport(respond)))
    result = api.post(f'/api/v2/devices/{device_id}/diagnose', headers={'Authorization':'Bearer legacy-test-operator'})
    assert result.status_code == 200
    assert 'firewall hỏng' not in result.text
    assert 'event: notice' in result.text and 'HTTPS thất bại' in result.text
    assert 'event: tool_result' in result.text and '21:05:03' in result.text
    assert '"status":"ok"' in result.text


def test_diagnostics_telemetry_and_topology_have_explicit_utc(api):
    from sqlalchemy.orm import Session
    from services.monitoring.models import Device, CheckResult, DiagnosticResult, Metric
    at = datetime(2026, 12, 3, 14, 3)
    with Session(api.test_engine) as session:
        device = Device(name='clock-api', host='private.internal', service_type='https', authorized=True, enabled=True)
        session.add(device)
        session.flush()
        device_id = device.id
        session.add_all([
            CheckResult(device_id=device_id, checked_at=at, ok=True),
            DiagnosticResult(device_id=device_id, measured_at=at, actor='operator', protocol='https', source='monitoring.probe', result={'ok':True}),
            Metric(device_id=device_id, measured_at=at, name='latency', value=1.0, unit='ms'),
        ])
        session.commit()
    headers = {'Authorization':'Bearer legacy-test-viewer'}
    diagnostics = api.get(f'/api/v2/devices/{device_id}/diagnostics', headers=headers).json()
    telemetry = api.get(f'/api/v2/telemetry?device_id={device_id}', headers=headers).json()
    topology = api.get('/api/v2/topology', headers=headers).json()
    assert diagnostics[0]['measured_at'].endswith('+00:00')
    assert telemetry['metrics'][0]['measured_at'].endswith('+00:00')
    assert topology['nodes'][0]['last_measured_at'].endswith('+00:00')
