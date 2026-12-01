import json
import pytest
from fastapi.testclient import TestClient
from shared.contracts import ToolCall, ToolResult
from shared.product_contracts import ProductTarget, ProductChatInput
from services.agent.product import bind_call, safe_tool_result, is_casual_greeting
from services.agent.tool_handler import ToolValidationError
from tests.test_unified_auth import api, login


def test_model_cannot_probe_arbitrary_targets_or_ports():
    target=ProductTarget(device_id=1,alias='device-1',host='127.0.0.1',service_type='tcp',port=8000)
    assert bind_call(ToolCall(name='ping_host',arguments={'host':'device-1','count':1}),[target]).arguments['host']=='127.0.0.1'
    for call in [ToolCall(name='ping_host',arguments={'host':'8.8.8.8'}),ToolCall(name='check_port',arguments={'host':'device-1','port':22}),ToolCall(name='read_log',arguments={'log_id':'sample'})]:
        with pytest.raises(ToolValidationError):bind_call(call,[target])
    result=safe_tool_result(ToolResult(name='dns_lookup',ok=True,simulated=False,data={'host':'private.local','addresses':['10.0.0.1']}))
    assert result.data=={'address_count':1}
    assert 'private.local' not in result.model_dump_json()


def test_greetings_are_conversational_and_do_not_match_network_requests():
    assert is_casual_greeting('hi')
    assert is_casual_greeting('Xin chào bạn nhé!')
    assert is_casual_greeting('hi thui')
    assert not is_casual_greeting('Kiểm tra DNS giúp tôi')
    assert not is_casual_greeting('Phân tích tình trạng thiết bị')


def test_private_agent_rejects_unauthenticated_requests(monkeypatch):
    from services.agent.main import app
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN','test-internal-secret')
    response=TestClient(app).post('/api/v2/chat',json={'question':'Đọc dữ liệu','targets':[],'evidence':{}})
    assert response.status_code==401


def test_chat_context_from_database_and_gateway_failure_keeps_evidence(api,monkeypatch):
    data=login(api);h={'X-CSRF-Token':data['csrf_token']}
    d=api.post('/api/v2/devices',json={'name':'Private target','host':'127.0.0.1','service_type':'http','authorized':True},headers=h).json()
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN',raising=False)
    response=api.post('/api/v2/chat',json={'question':'Phân tích Private target 127.0.0.1','device_id':d['id']},headers=h)
    assert response.status_code==200
    assert 'event: context' in response.text and 'postgresql' in response.text and 'event: error' in response.text
    assert '127.0.0.1' not in response.text
    forged=api.post('/api/v2/chat',json={'question':'test','evidence':{'fake':True}},headers=h)
    assert forged.status_code==422
