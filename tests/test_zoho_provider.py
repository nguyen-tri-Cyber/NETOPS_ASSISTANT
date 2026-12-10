"""QuickML contract through the gateway, without contacting an external service."""
import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from services.llm_gateway import main as gateway


ENDPOINT = 'https://console.catalyst.zoho.com/quickml/v1/project/167167000000021001/genai/endpoints/glm-flash-47/generate'


@pytest.fixture
def zoho(monkeypatch):
    values = {'LLM_MODE': 'zoho', 'ZOHO_ENDPOINT_URL': ENDPOINT,
              'ZOHO_ACCESS_TOKEN': 'test-oauth-placeholder', 'ZOHO_ENDPOINT_KEY': 'test-endpoint-placeholder',
              'ZOHO_ORG_ID': '949567243', 'ZOHO_ENVIRONMENT': 'Development'}
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    for name in ('ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN'):
        monkeypatch.setenv(name, '')
    monkeypatch.setattr(gateway, 'load_local_env', lambda: {})
    monkeypatch.setattr(gateway.asyncio, 'sleep', AsyncMock())


def transport(monkeypatch, handler):
    original = httpx.AsyncClient
    monkeypatch.setattr(gateway.httpx, 'AsyncClient', lambda **kw: original(
        **kw, transport=httpx.MockTransport(handler)))


def reply(text='Kết quả đã đo.', **overrides):
    return {'data': [{'data': text}], 'usage': {'prompt_tokens': 11, 'completion_tokens': 179,
            'total_tokens': 190}, 'model': 'crm-di-glm47b_30b_it', **overrides}


def test_answer_uses_screenshot_contract_and_reports_real_usage(zoho, monkeypatch, gateway_client):
    def respond(request):
        assert str(request.url) == ENDPOINT
        assert request.method == 'POST'
        assert request.headers['Authorization'] == 'Zoho-oauthtoken test-oauth-placeholder'
        assert request.headers['x-quickml-endpoint-key'] == 'test-endpoint-placeholder'
        assert request.headers['CATALYST-ORG'] == '949567243'
        assert request.headers['Environment'] == 'Development'
        payload = json.loads(request.content)
        assert set(payload) == {'prompt'}
        assert 'DNS localhost' in payload['prompt']
        assert 'DỮ LIỆU KHÔNG TIN CẬY' in payload['prompt']
        assert 'test-oauth-placeholder' not in payload['prompt']
        return httpx.Response(200, json=reply())
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/answer', json={'question': 'DNS localhost', 'results': []})
    assert response.status_code == 200
    assert 'Kết quả đã đo.' in response.text
    assert '"input_tokens":11' in response.text and '"output_tokens":179' in response.text
    assert '"simulated":false' in response.text and '"status":"ok"' in response.text


def test_conversation_history_reaches_zoho_and_actual_model_is_reported(zoho, monkeypatch, gateway_client):
    def respond(request):
        messages = json.loads(json.loads(request.content)['prompt'].split('Messages: ', 1)[1])
        assert [message['role'] for message in messages] == ['system', 'user', 'assistant', 'user']
        assert messages[1]['content'] == 'My reference is alpha.'
        assert messages[2]['content'] == 'I will remember alpha.'
        return httpx.Response(200, json=reply(text='alpha'))
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/answer', json={
        'question':'What reference did I give?', 'results':[], 'messages':[
            {'role':'user','content':'My reference is alpha.'},
            {'role':'assistant','content':'I will remember alpha.'}]})
    assert response.status_code == 200
    assert '"provider":"zoho"' in response.text
    assert '"model":"crm-di-glm47b_30b_it"' in response.text
    health = gateway_client.get('/health').json()
    assert health['model'] == 'crm-di-glm47b_30b_it'
    assert health['deployment'] == 'glm-flash-47'


@pytest.mark.parametrize('missing', ['ZOHO_ACCESS_TOKEN', 'ZOHO_ENDPOINT_KEY', 'ZOHO_ENDPOINT_URL', 'ZOHO_ORG_ID'])
def test_missing_configuration_fails_before_network(zoho, monkeypatch, missing, gateway_client):
    monkeypatch.setenv(missing, '')
    transport(monkeypatch, lambda req: pytest.fail('Must not send incomplete credentials'))
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert response.status_code == 503
    assert 'test-oauth-placeholder' not in response.text


@pytest.mark.parametrize('body', [None, {}, {'data': []}, reply(text=''), reply(text={'bad': 'shape'}),
                                 reply(usage={'prompt_tokens': -1}), reply(usage={'completion_tokens': 'lots'})])
def test_malformed_response_emits_error_without_mock_fallback(zoho, monkeypatch, body, gateway_client):
    transport(monkeypatch, lambda req: httpx.Response(200, json=body))
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert 'event: error' in response.text and '"status":"error"' in response.text
    assert 'event: delta' not in response.text


def test_missing_usage_is_unknown_not_fabricated(zoho, monkeypatch, gateway_client):
    transport(monkeypatch, lambda req: httpx.Response(200, json=reply(usage=None)))
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert '"input_tokens":null' in response.text
    assert '"status":"ok"' in response.text


@pytest.mark.parametrize('status,attempts', [(401, 1), (403, 1), (429, 3), (503, 3)])
def test_bounded_retries_and_no_upstream_secret_leak(zoho, monkeypatch, status, attempts, gateway_client):
    calls = []
    def respond(request):
        calls.append(request)
        return httpx.Response(status, text='test-oauth-placeholder test-endpoint-placeholder')
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert len(calls) == attempts
    assert '"status":"error"' in response.text
    assert 'test-oauth-placeholder' not in response.text


@pytest.mark.parametrize('calls,code', [
    ([{'name': 'dns_lookup', 'arguments': {'host': 'localhost'}}], 200),
    ([], 200),
    ([{'name': 'read_log', 'arguments': {'log_id': 'sample'}}], 502),
    ([{'name': 'dns_lookup', 'arguments': {'host': 'localhost;whoami'}}], 502),
    ([{'name': 'dns_lookup', 'arguments': {'host': 'localhost'}}] * 4, 502),
])
def test_plan_uses_json_and_preserves_tool_validation(zoho, monkeypatch, calls, code, gateway_client):
    def respond(request):
        prompt = json.loads(request.content)['prompt']
        assert 'dns_lookup' in prompt and 'JSON' in prompt
        return httpx.Response(200, json=reply(text=json.dumps({'calls': calls})))
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/plan', json={
        'question': 'DNS localhost', 'allowed_tools': ['dns_lookup']})
    assert response.status_code == code
    if code == 200:
        assert response.json()['calls'] == calls


@pytest.mark.parametrize('name,value', [('ZOHO_ENDPOINT_URL', 'http://example.com/generate'),
                                       ('ZOHO_ENVIRONMENT', 'invalid')])
def test_invalid_configuration_rejected(zoho, monkeypatch, name, value, gateway_client):
    monkeypatch.setenv(name, value)
    assert gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []}).status_code == 503




def test_expired_token_refreshes_once_and_reuses_new_token(zoho, monkeypatch, gateway_client):
    from urllib.parse import parse_qs
    for key in ('ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN'):
        monkeypatch.setenv(key, 'test-' + key.lower())
    calls = []
    def respond(request):
        calls.append(request)
        if request.url.path == '/oauth/v2/token':
            assert request.url.host == 'accounts.zoho.com'
            fields = parse_qs(request.content.decode())
            assert fields['grant_type'] == ['refresh_token']
            assert fields['client_secret'] == ['test-zoho_client_secret']
            assert not request.url.query
            return httpx.Response(200, json={'access_token': 'test-refreshed-token', 'expires_in': 3600})
        if request.headers['Authorization'] == 'Zoho-oauthtoken test-oauth-placeholder':
            return httpx.Response(401)
        assert request.headers['Authorization'] == 'Zoho-oauthtoken test-refreshed-token'
        return httpx.Response(200, json=reply())
    transport(monkeypatch, respond)
    with gateway_client as client:
        for _ in range(2):
            result = client.post('/v1/answer', json={'question': 'DNS', 'results': []})
            assert '"status":"ok"' in result.text
            assert 'test-refreshed-token' not in result.text
    assert sum(request.url.path == '/oauth/v2/token' for request in calls) == 1


def test_refresh_failure_does_not_leak_oauth_response(zoho, monkeypatch, gateway_client):
    for key in ('ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN'):
        monkeypatch.setenv(key, 'test-failing-' + key.lower())
    def respond(request):
        if request.url.path == '/oauth/v2/token':
            return httpx.Response(200, json={'error': 'invalid_client', 'secret': 'private-upstream-text'})
        return httpx.Response(401)
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert '"status":"error"' in response.text
    assert 'private-upstream-text' not in response.text


def test_refresh_cache_serializes_requests_and_renews_before_expiry(monkeypatch):
    import asyncio
    from services.llm_gateway import zoho_oauth
    settings = {'ZOHO_CLIENT_ID': 'test-client', 'ZOHO_CLIENT_SECRET': 'test-secret',
                'ZOHO_REFRESH_TOKEN': 'test-refresh'}
    clock = [100.0]
    monkeypatch.setattr(zoho_oauth.time, 'monotonic', lambda: clock[0])
    requests = []
    async def respond(request):
        requests.append(request)
        return httpx.Response(200, json={'access_token': 'new-token-' + str(len(requests)), 'expires_in': 3600})
    async def verify():
        cache = zoho_oauth.TokenCache()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            first = await asyncio.gather(*(cache.get(lambda key: settings.get(key, ''), client) for _ in range(8)))
            assert first == ['new-token-1'] * 8
            clock[0] += 3600
            assert await cache.get(lambda key: settings.get(key, ''), client) == 'new-token-2'
    asyncio.run(verify())
    assert len(requests) == 2


def test_auth_failure_after_transient_errors_stays_bounded(zoho, monkeypatch, gateway_client):
    for key in ('ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN'):
        monkeypatch.setenv(key, 'test-bounded-' + key.lower())
    statuses = iter((503, 503, 401))
    calls = []
    def respond(request):
        calls.append(request)
        return httpx.Response(next(statuses))
    transport(monkeypatch, respond)
    response = gateway_client.post('/v1/answer', json={'question': 'DNS', 'results': []})
    assert '"status":"error"' in response.text and len(calls) == 3
