"""Production portal is served by the API and has no legacy demo endpoints."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from services.monitoring.db import Base
from services.monitoring.main import create_app

@pytest.fixture
def monitor(monkeypatch):
    for role in ('admin', 'operator', 'viewer'):
        monkeypatch.setenv(f'MONITOR_{role.upper()}_TOKEN', f'portal-test-{role}')
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as client:
        yield client
    engine.dispose()

@pytest.mark.parametrize('role', ['admin', 'operator', 'viewer'])
def test_session_role_is_server_verified(monitor, role):
    result = monitor.get('/api/v2/session', headers={'Authorization': f'Bearer portal-test-{role}'})
    assert result.status_code == 200
    assert result.json() == {'role': role, 'mode': 'production'}
    assert 'portal-test' not in result.text

def test_portal_and_assets_are_available_without_exposing_data(monitor):
    assert monitor.get('/').status_code == 200
    assert 'portal-assets/app.js' in monitor.get('/').text
    assert monitor.get('/portal-assets/app.js').status_code == 200
    assert monitor.get('/api/v2/session').status_code == 401
    assert monitor.get('/.env').status_code == 404

@pytest.mark.parametrize('path', ['/lab/chapter7', '/lab/guide', '/static/js/chat_view.js', '/api/v1/status'])
def test_legacy_routes_are_not_shipped(monitor, path):
    assert monitor.get(path).status_code == 404
