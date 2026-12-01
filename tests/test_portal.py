"""Portal integration contracts; isolated DB, no production data or credentials."""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from services.monitoring.db import Base
from services.monitoring.main import create_app
from services.frontend.main import app as frontend


@pytest.fixture
def monitor(monkeypatch):
    monkeypatch.setenv('NETOPS_ENABLE_LAB_UI','1')
    for role in ("admin", "operator", "viewer"):
        monkeypatch.setenv(f"MONITOR_{role.upper()}_TOKEN", f"portal-test-{role}")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with TestClient(create_app(engine)) as api:
        yield api
    engine.dispose()


@pytest.mark.parametrize("role", ["admin", "operator", "viewer"])
def test_session_role_is_server_verified(monitor, role):
    response = monitor.get("/api/v2/session", headers={"Authorization": f"Bearer portal-test-{role}"})
    assert response.status_code == 200
    assert response.json() == {"role": role, "mode": "production"}
    assert "portal-test" not in response.text


def test_session_requires_auth(monitor):
    assert monitor.get("/api/v2/session").status_code == 401


def test_shared_portal_and_separate_lab(monitor):
    for api in (monitor, TestClient(frontend)):
        page = api.get("/")
        assert page.status_code == 200
        assert "portal-assets/app.js" in page.text
        assert 'lang="vi"' in page.text
        assert api.get("/portal-assets/app.js").status_code == 200
        lab = api.get("/lab/chapter7")
        assert lab.status_code == 200
        assert 'id="question"' in lab.text
        assert "Khu vực Lab" in lab.text
        assert api.get("/lab/guide").status_code == 200
        assert api.get("/lab/../../.env").status_code == 404


def test_frontend_proxy_preserves_auth_status_and_stream(monkeypatch):
    from services.frontend import portal_routes
    calls = []

    async def upstream(request):
        calls.append(request)
        if request.url.path.endswith("diagnose"):
            return httpx.Response(200, content=b'event: done\ndata: {"status":"ok"}\n\n',
                                  headers={"content-type": "text/event-stream"})
        return httpx.Response(403, json={"detail": "Insufficient role"})

    factory = httpx.AsyncClient
    monkeypatch.setattr(portal_routes, "upstream_client", lambda: factory(transport=httpx.MockTransport(upstream)))
    with TestClient(frontend) as api:
        response = api.get("/api/v2/devices?limit=20", headers={"Authorization": "Bearer test-only", "Cookie": "private=yes"})
        assert response.status_code == 403
        assert calls[0].url.path == "/api/v2/devices"
        assert calls[0].url.query == b"limit=20"
        assert calls[0].headers["authorization"] == "Bearer test-only"
        assert calls[0].headers['cookie'] == 'private=yes'
        response = api.post("/api/v2/devices/1/diagnose")
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.text.endswith('\n\n')
        assert response.headers["cache-control"] == "no-store"


def test_proxy_backend_unavailable_is_explicit(monkeypatch):
    from services.frontend import portal_routes
    async def unavailable(request):
        raise httpx.ConnectError("private internal hostname")
    factory = httpx.AsyncClient
    monkeypatch.setattr(portal_routes, "upstream_client", lambda: factory(transport=httpx.MockTransport(unavailable)))
    response = TestClient(frontend).get("/api/v2/devices")
    assert response.status_code == 503
    assert "private internal" not in response.text
