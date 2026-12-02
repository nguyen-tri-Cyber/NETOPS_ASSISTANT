import httpx
from fastapi.testclient import TestClient

from infra.https_proxy.product_tls import create_proxy_app


def test_tls_proxy_preserves_origin_session_status_and_stream():
    def upstream(request):
        assert request.headers['host'] == 'noc.local'
        assert request.headers['x-forwarded-proto'] == 'https'
        assert request.headers['x-forwarded-for'] != 'spoofed'
        assert request.headers['cookie'] == 'netops_session=local'
        assert request.headers['x-csrf-token'] == 'csrf'
        return httpx.Response(429, headers={'content-type': 'text/event-stream', 'retry-after': '60',
            'set-cookie': 'netops_session=new; Secure; HttpOnly'},
            content=b'event: error\ndata: {"code":"RATE_LIMIT"}\n\n')
    app = create_proxy_app('http://monitor-api:8010', transport=httpx.MockTransport(upstream))
    with TestClient(app, base_url='https://noc.local') as client:
        result = client.post('/api/v2/chat', headers={'Cookie': 'netops_session=local',
            'X-CSRF-Token': 'csrf', 'X-Forwarded-For': 'spoofed', 'Origin': 'https://noc.local'}, json={'question': 'hello'})
        assert result.status_code == 429
        assert result.headers['retry-after'] == '60'
        assert 'Secure' in result.headers['set-cookie']
        assert 'RATE_LIMIT' in result.text


def test_tls_proxy_upstream_failure_returns_503():
    def unavailable(request):
        raise httpx.ConnectError('unavailable')
    with TestClient(create_proxy_app('http://monitor-api:8010', transport=httpx.MockTransport(unavailable))) as client:
        assert client.get('/').status_code == 503
