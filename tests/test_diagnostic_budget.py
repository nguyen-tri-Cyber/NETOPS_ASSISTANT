import json

import httpx
import pytest
from fastapi.testclient import TestClient

from services.agent import product
from services.agent.main import app
from services.agent.llm_client import LLMGatewayError
from shared.contracts import PlanResponse, ToolCall, ToolResult


@pytest.mark.parametrize('scenario', ['three_calls', 'invalid_target', 'duplicates', 'plan_failure'])
def test_plan_problems_do_not_discard_measured_evidence(monkeypatch, scenario):
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN', 'budget-test-token')
    original = httpx.AsyncClient
    monkeypatch.setattr(product.httpx, 'AsyncClient', lambda **kw: original(**kw,
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'mode':'zoho'}))))
    async def metrics(_target):
        return None
    async def plan(*_args):
        if scenario == 'plan_failure':
            raise LLMGatewayError('LLM_PLAN_ERROR', 'invalid provider plan')
        host = 'unapproved.example' if scenario == 'invalid_target' else 'device-17'
        if scenario == 'duplicates':
            return PlanResponse(calls=[
                ToolCall(name='dns_lookup', arguments={'host':'device-17'}),
                ToolCall(name='dns_lookup', arguments={'host':'device-17'}),
                ToolCall(name='ping_host', arguments={'host':'device-17'}),
            ])
        return PlanResponse(calls=[
            ToolCall(name='ping_host', arguments={'host':host}),
            ToolCall(name='dns_lookup', arguments={'host':'device-17'}),
            ToolCall(name='check_port', arguments={'host':'device-17', 'port':443}),
        ])
    executed = []
    async def tool(_client, _cid, call):
        executed.append(call)
        assert call.arguments['host'] == 'private.internal'
        return ToolResult(name=call.name, ok=True, simulated=False,
            data={'reachable':True, 'addresses':['10.0.0.1'], 'status':'open'})
    async def answer(_client, _question, results, _request, **_kwargs):
        assert len(results) <= 3
        assert results[0].data['selected_device']['checks'][0]['error_code'] == 'DNS_RESOLUTION_FAILED'
        yield {'event':'delta', 'data':{'text':'{"observations":["check-42"],"next_steps":[]}'}}
    monkeypatch.setattr(product, 'monitoring_metrics', metrics)
    monkeypatch.setattr(product, 'request_plan', plan)
    monkeypatch.setattr(product, 'execute_real_mcp_tool', tool)
    monkeypatch.setattr(product, 'stream_answer', answer)
    response = TestClient(app).post('/api/v2/chat', headers={'Authorization':'Bearer budget-test-token'}, json={
        'question':'Phân tích sự cố DNS', 'targets':[
            {'device_id':17, 'alias':'device-17', 'host':'private.internal', 'service_type':'https', 'port':443}],
        'evidence':{'selected_device':{'device_id':17, 'service_type':'https', 'checks':[
            {'id':42, 'at':'2026-12-03T14:37:25+00:00', 'ok':False, 'error_code':'DNS_RESOLUTION_FAILED'}]}},
    })
    assert 'event: error' not in response.text
    assert '"status":"ok"' in response.text
    assert 'HTTPS thất bại' in response.text and '"check-42"' in response.text
    assert 'private.internal' not in response.text
    assert len(executed) == (0 if scenario == 'plan_failure' else 2)
    assert len({call.name for call in executed}) == len(executed)


def test_agent_requests_its_actual_two_call_budget(monkeypatch):
    import asyncio
    from services.agent.llm_client import request_plan
    def respond(request):
        assert json.loads(request.content)['max_calls'] == 2
        return httpx.Response(200, json={'calls':[]})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            await request_plan(client, 'DNS device-17', ['dns_lookup'])
    asyncio.run(run())


def test_gateway_obeys_agent_budget_even_if_provider_returns_three(monkeypatch, gateway_client):
    from contextlib import asynccontextmanager
    from services.llm_gateway import main as gateway
    monkeypatch.setenv('LLM_MODE', 'gemini')
    monkeypatch.setenv('GEMINI_API_KEY', 'budget-test-key')
    monkeypatch.setenv('GEMINI_MODEL', 'budget-test-model')
    @asynccontextmanager
    async def provider(_headers, messages, **_options):
        assert 'at most 2 calls' in messages[0]['content']
        yield httpx.Response(200, json={'choices':[{'finish_reason':'tool_calls', 'message':{'tool_calls':[
            {'function':{'name':'dns_lookup', 'arguments':'{"host":"device-17"}'}}
            for _ in range(3)
        ]}}]})
    monkeypatch.setattr(gateway, 'provider_response', provider)
    result = gateway_client.post('/v1/plan', json={
        'question':'DNS device-17', 'allowed_tools':['dns_lookup'], 'max_calls':2})
    assert result.status_code == 200
    assert len(result.json()['calls']) == 2
