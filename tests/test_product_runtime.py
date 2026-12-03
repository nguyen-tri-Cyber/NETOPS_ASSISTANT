"""Only the authenticated product and real AI providers are deployable."""
import httpx
import pytest
from fastapi.testclient import TestClient
from services.agent import main as agent
from services.agent import product
from services.llm_gateway import main as gateway


@pytest.mark.parametrize('provider', ['zoho', 'gemini', 'mock', 'connected'])
def test_product_accepts_real_providers_only(monkeypatch, provider):
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN', 'runtime-test-only')
    original = httpx.AsyncClient
    monkeypatch.setattr(product.httpx, 'AsyncClient', lambda **kw: original(
        **kw, transport=httpx.MockTransport(lambda request: httpx.Response(200, json={'mode': provider}))))
    async def answer(*args, **kwargs):
        yield {'event': 'delta', 'data': {'text': 'Sẵn sàng.'}}
        yield {'event': 'usage', 'data': {'simulated': False}}
    monkeypatch.setattr(product, 'stream_answer', answer)
    result = TestClient(agent.app).post('/api/v2/chat',
        headers={'Authorization': 'Bearer runtime-test-only'},
        json={'question': 'Xin chào', 'targets': [], 'evidence': {}})
    assert result.status_code == 200
    if provider in ('zoho', 'gemini'):
        assert '"status":"ok"' in result.text and 'event: error' not in result.text
    else:
        assert '"status":"error"' in result.text and 'event: delta' not in result.text


def test_removed_agent_demo_endpoint():
    assert TestClient(agent.app).post('/api/v1/chat', json={'question': 'hello'}).status_code == 404


def test_gateway_rejects_mock_configuration(monkeypatch):
    monkeypatch.setenv('LLM_MODE', 'mock')
    with pytest.raises(ValueError):
        gateway.mode()
