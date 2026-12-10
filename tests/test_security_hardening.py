import ipaddress

import pytest
from fastapi.testclient import TestClient

from services.llm_gateway.main import app as gateway
from services.mcp_tools.security import validate_address_scope
from tests.test_monitoring_v2 import client


def test_portal_uses_bounded_content_policy_and_no_public_api_schema(monkeypatch):
    api, _ = client(monkeypatch)
    for path in ('/docs', '/redoc', '/openapi.json'):
        assert api.get(path).status_code == 404
    portal = api.get('/')
    assert portal.status_code == 200
    policy = portal.headers['content-security-policy']
    for rule in ("default-src 'none'", "script-src 'self'", "frame-ancestors 'none'", "connect-src 'self'"):
        assert rule in policy
    assert "script-src 'self' 'unsafe-inline'" not in policy


@pytest.mark.parametrize('path', ['/v1/plan', '/v1/answer', '/v1/data-plan'])
def test_model_routes_require_internal_authentication(monkeypatch, path):
    monkeypatch.setenv('NETOPS_INTERNAL_TOKEN', 'isolated-gateway-test')
    api = TestClient(gateway)
    assert api.get('/health').status_code == 200
    assert api.post(path, json={}).status_code == 401
    denied = api.post(path, json={}, headers={'Authorization': 'Bearer different-test-token'})
    assert denied.status_code == 401
    assert denied.headers['www-authenticate'] == 'Bearer'
    monkeypatch.delenv('NETOPS_INTERNAL_TOKEN')
    assert api.post(path, json={}).status_code == 503


def test_https_login_cookie_has_required_attributes(monkeypatch):
    seeded, _ = client(monkeypatch)
    monkeypatch.setenv('NETOPS_ADMIN_USERNAME', 'admin')
    monkeypatch.setenv('NETOPS_ADMIN_PASSWORD', 'isolated-login-test')
    monkeypatch.setenv('NETOPS_COOKIE_SECURE', '1')
    with TestClient(seeded.app, base_url='https://testserver') as api:
        response = api.post('/api/v2/auth/login', json={
            'username': 'admin', 'password': 'isolated-login-test',
        })
        assert response.status_code == 200
        attributes = {part.strip().lower() for part in response.headers['set-cookie'].split(';')[1:]}
        assert {'secure', 'httponly', 'samesite=lax'} <= attributes
        assert api.get('/api/v2/session').status_code == 200


def test_portal_does_not_grant_cross_origin_access(monkeypatch):
    api, _ = client(monkeypatch)
    response = api.options('/api/v2/devices', headers={
        'Origin': 'https://portal.example.test',
        'Access-Control-Request-Method': 'GET',
    })
    assert 'access-control-allow-origin' not in response.headers


@pytest.mark.parametrize('address', ['169.254.24.8', 'fe80::24', '::ffff:169.254.24.8'])
def test_link_local_is_outside_probe_policy_even_with_an_allowlist(address):
    ip = ipaddress.ip_address(address)
    with pytest.raises(ValueError):
        validate_address_scope([ip], (ipaddress.ip_network(f'{ip}/{ip.max_prefixlen}'),))
