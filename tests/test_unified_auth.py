import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from services.monitoring.db import Base
from services.monitoring.main import create_app


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv('NETOPS_ADMIN_USERNAME', 'admin')
    monkeypatch.setenv('NETOPS_ADMIN_PASSWORD', 'test-password-for-unified')
    monkeypatch.setenv('MONITOR_ADMIN_TOKEN', 'legacy-test-admin')
    monkeypatch.setenv('MONITOR_OPERATOR_TOKEN', 'legacy-test-operator')
    monkeypatch.setenv('MONITOR_VIEWER_TOKEN', 'legacy-test-viewer')
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as client:
        client.test_engine=engine
        yield client
    engine.dispose()


def login(api):
    response=api.post('/api/v2/auth/login',json={'username':'admin','password':'test-password-for-unified'})
    assert response.status_code==200
    return response.json()


def test_login_cookie_auto_session_and_logout(api):
    data=login(api)
    assert data['role']=='admin' and data['username']=='admin'
    assert 'HttpOnly' in api.cookies.jar._cookies['testserver.local']['/']['netops_session']._rest
    assert api.get('/api/v2/session').json()['username']=='admin'
    assert api.get('/api/v2/devices').status_code==200
    assert api.post('/api/v2/auth/logout').status_code==403
    assert api.post('/api/v2/auth/logout',headers={'X-CSRF-Token':data['csrf_token']}).status_code==204
    assert api.get('/api/v2/devices').status_code==401


def test_cookie_mutation_requires_csrf_and_origin(api):
    data=login(api)
    payload={'name':'Unified HTTP','host':'127.0.0.1','service_type':'http','authorized':True}
    assert api.post('/api/v2/devices',json=payload).status_code==403
    headers={'X-CSRF-Token':data['csrf_token'],'Origin':'https://evil.example'}
    assert api.post('/api/v2/devices',json=payload,headers=headers).status_code==403
    headers['Origin']='http://testserver'
    assert api.post('/api/v2/devices',json=payload,headers=headers).status_code==201


def test_invalid_login_and_viewer_role(api):
    assert api.post('/api/v2/auth/login',json={'username':'admin','password':'wrong'}).status_code==401
    data=login(api)
    headers={'X-CSRF-Token':data['csrf_token']}
    assert api.post('/api/v2/users',json={'username':'reader','password':'viewer-long-test-password','role':'viewer'},headers=headers).status_code==201
    api.post('/api/v2/auth/logout',headers=headers)
    viewer=api.post('/api/v2/auth/login',json={'username':'reader','password':'viewer-long-test-password'})
    assert viewer.status_code==200
    assert api.get('/api/v2/devices').status_code==200
    assert api.get('/api/v2/users').status_code==403
    assert api.post('/api/v2/devices',json={},headers={'X-CSRF-Token':viewer.json()['csrf_token']}).status_code==403


def test_legacy_automation_still_works(api):
    assert api.get('/api/v2/devices',headers={'Authorization':'Bearer legacy-test-viewer'}).status_code==200


def test_browser_login_does_not_require_api_tokens(api,monkeypatch):
    monkeypatch.delenv('MONITOR_ADMIN_TOKEN')
    assert api.get('/api/v2/session').status_code==401
    login(api)
    assert api.get('/api/v2/devices').status_code==200


def test_cookie_session_is_rate_limited(api,monkeypatch):
    login(api)
    monkeypatch.setenv('MONITOR_RATE_LIMIT_PER_MINUTE','1')
    assert api.get('/api/v2/devices').status_code==200
    assert api.get('/api/v2/devices').status_code==429


def test_session_rotation_expiry_and_password_hash(api):
    from sqlalchemy.orm import Session
    from sqlalchemy import select
    from datetime import timedelta
    from services.monitoring.models import ApiUser,UserSession,utcnow
    login(api)
    old=api.cookies.get('netops_session')
    login(api)
    current=api.cookies.get('netops_session')
    assert old!=current
    with Session(api.test_engine) as session:
        users=session.scalars(select(ApiUser)).all()
        assert users[0].password_hash.startswith('scrypt$')
        assert 'test-password-for-unified' not in users[0].password_hash
        rows=session.scalars(select(UserSession)).all()
        assert len(rows)==1 and rows[0].token_hash!=current
        rows[0].expires_at=utcnow()-timedelta(seconds=1)
        session.commit()
    assert api.get('/api/v2/devices').status_code==401


def test_login_does_not_reset_existing_password_and_rejects_foreign_origin(api,monkeypatch):
    login(api)
    monkeypatch.setenv('NETOPS_ADMIN_PASSWORD','new-incorrect-bootstrap-password')
    assert api.post('/api/v2/auth/login',json={'username':'admin','password':'new-incorrect-bootstrap-password'}).status_code==401
    assert api.post('/api/v2/auth/login',json={'username':'admin','password':'test-password-for-unified'},headers={'Origin':'https://evil.example'}).status_code==403
    assert api.post('/api/v2/auth/login',json={'username':'admin','password':'test-password-for-unified'}).status_code==200
