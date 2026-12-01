import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from services.monitoring.db import Base
from services.monitoring.main import create_app
from services.monitoring.models import Device, CheckResult
from services.monitoring.probe import probe
from services.monitoring.worker import run_once
from services.monitoring.db import make_session_factory
from services.mcp_tools.config import Settings


def client(monkeypatch):
    monkeypatch.setenv("MONITOR_ADMIN_TOKEN", "test-secret")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return TestClient(create_app(engine)), engine


def headers():
    return {"Authorization": "Bearer test-secret"}


def test_device_crud_and_authorization(monkeypatch):
    api, engine = client(monkeypatch)
    payload = {"name": "Lab web", "host": "127.0.0.1", "service_type": "tcp", "port": 9, "authorized": True}
    assert api.post("/api/v2/devices", json=payload).status_code == 401
    created = api.post("/api/v2/devices", json=payload, headers=headers())
    assert created.status_code == 201
    did = created.json()["id"]
    assert api.get("/api/v2/devices", headers=headers()).json()[0]["id"] == did
    assert api.post("/api/v2/devices", json=payload, headers=headers()).status_code == 409
    payload["authorized"] = False
    assert api.put(f"/api/v2/devices/{did}", json=payload, headers=headers()).json()["authorized"] is False
    assert api.post(f"/api/v2/devices/{did}/check", headers=headers()).status_code == 403
    assert api.delete(f"/api/v2/devices/{did}", headers=headers()).status_code == 204
    assert api.get(f"/api/v2/devices/{did}", headers=headers()).status_code == 404


def test_out_of_scope_never_probes(monkeypatch):
    api, engine = client(monkeypatch)
    data = {"name": "External", "host": "8.8.8.8", "service_type": "tcp", "port": 53, "authorized": True}
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    assert api.post(f"/api/v2/devices/{did}/check", headers=headers()).status_code == 403


def test_real_http_check_and_history(monkeypatch):
    api, engine = client(monkeypatch)
    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(200)
            self.end_headers()
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        data = {"name": "Local web", "host": "127.0.0.1", "service_type": "http", "port": server.server_port, "authorized": True}
        did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
        result = api.post(f"/api/v2/devices/{did}/check", headers=headers())
        assert result.status_code == 200
        assert result.json()["ok"] is True and result.json()["http_status"] == 200
        assert len(api.get(f"/api/v2/devices/{did}/checks", headers=headers()).json()) == 1
        assert len(api.get(f"/api/v2/devices/{did}/metrics", headers=headers()).json()) == 1
    finally:
        server.shutdown()


def test_worker_persists_real_tcp_result(monkeypatch):
    api, engine = client(monkeypatch)
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    try:
        data = {"name": "Local tcp", "host": "127.0.0.1", "service_type": "tcp", "port": server.getsockname()[1], "authorized": True}
        did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
        import asyncio
        sessions = make_session_factory(engine)
        assert asyncio.run(run_once(sessions))
        assert api.get(f"/api/v2/devices/{did}/checks", headers=headers()).json()[0]["ok"] is True
        assert asyncio.run(run_once(sessions)) == []
    finally:
        server.close()


def test_incident_opens_after_three_real_failures_and_recovers_after_two_successes(monkeypatch):
    api, engine = client(monkeypatch)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    port = listener.getsockname()[1]
    listener.close()
    data = {"name": "Fault lab", "host": "127.0.0.1", "service_type": "tcp", "port": port, "authorized": True}
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    for _ in range(2):
        assert api.post(f"/api/v2/devices/{did}/check", headers=headers()).json()["ok"] is False
    assert api.get("/api/v2/incidents", headers=headers()).json() == []
    api.post(f"/api/v2/devices/{did}/check", headers=headers())
    incidents = api.get("/api/v2/incidents", headers=headers()).json()
    assert len(incidents) == 1 and incidents[0]["recovered_at"] is None
    iid = incidents[0]["id"]
    assert api.post(f"/api/v2/incidents/{iid}/acknowledge", headers=headers()).json()["acknowledged_by"] == "admin"
    server = socket.socket()
    server.bind(("127.0.0.1", port))
    server.listen(5)
    try:
        for _ in range(2):
            assert api.post(f"/api/v2/devices/{did}/check", headers=headers()).json()["ok"] is True
        assert api.get("/api/v2/incidents?open_only=true", headers=headers()).json() == []
        assert api.get("/api/v2/incidents", headers=headers()).json()[0]["recovered_at"] is not None
    finally:
        server.close()


def test_telegram_notification_is_queued_once_and_sent_with_mock_transport(monkeypatch):
    import asyncio
    import httpx
    from services.monitoring.db import make_session_factory
    from services.monitoring.notify import send_pending
    api, engine = client(monkeypatch)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-only-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    data = {"name": "Alert lab", "host": "127.0.0.1", "service_type": "tcp", "port": 1, "authorized": True}
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    for _ in range(4):
        api.post(f"/api/v2/devices/{did}/check", headers=headers())
    assert len(api.get("/api/v2/notifications", headers=headers()).json()) == 1
    seen = []
    def responder(request):
        seen.append(request)
        return httpx.Response(200, json={"ok": True})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as client:
            sessions = make_session_factory(engine)
            assert await send_pending(sessions, client) == 1
            assert await send_pending(sessions, client) == 0
    asyncio.run(run())
    assert len(seen) == 1
    assert api.get("/api/v2/notifications", headers=headers()).json()[0]["status"] == "sent"


def test_notification_failure_never_marks_sent(monkeypatch):
    import asyncio
    import httpx
    from services.monitoring.db import make_session_factory
    from services.monitoring.notify import send_pending
    api, engine = client(monkeypatch)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-only-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    data = {"name": "Notify failure", "host": "127.0.0.1", "service_type": "tcp", "port": 1, "authorized": True}
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    for _ in range(3):
        api.post(f"/api/v2/devices/{did}/check", headers=headers())
    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(503, json={"ok": False}))
        async with httpx.AsyncClient(transport=transport) as client:
            sessions = make_session_factory(engine)
            assert await send_pending(sessions, client) == 0
    asyncio.run(run())
    note = api.get("/api/v2/notifications", headers=headers()).json()[0]
    assert note["status"] == "failed" and note["attempts"] == 1 and note["sent_at"] is None


def test_ai_evidence_is_measured_redacted_and_gateway_failure_is_explicit(monkeypatch):
    api, engine = client(monkeypatch)
    data = {"name": "Private hostname", "host": "127.0.0.1", "service_type": "tcp", "port": 1, "authorized": True}
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    api.post(f"/api/v2/devices/{did}/check", headers=headers())
    evidence = api.get(f"/api/v2/devices/{did}/evidence", headers=headers()).json()
    assert evidence["evidence"]["checks"][0]["ok"] is False
    assert evidence["assessment"]["confirmed"] and evidence["assessment"]["missing"]
    assert "127.0.0.1" not in str(evidence) and "Private hostname" not in str(evidence)
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:1")
    response = api.post(f"/api/v2/devices/{did}/diagnose", headers=headers())
    assert "LLM_UNAVAILABLE" in response.text and '"status":"error"' in response.text
    assert "simulated" not in response.text


def test_mcp_tools_read_only_and_reject_unauthorized_device(monkeypatch):
    import asyncio
    from services.monitoring.db import make_session_factory
    from services.monitoring.mcp_server import create_server
    api, engine = client(monkeypatch)
    allowed = {"name": "Allowed", "host": "127.0.0.1", "service_type": "tcp", "port": 1, "authorized": True}
    blocked = {**allowed, "name": "Blocked", "authorized": False}
    did = api.post("/api/v2/devices", json=allowed, headers=headers()).json()["id"]
    bid = api.post("/api/v2/devices", json=blocked, headers=headers()).json()["id"]
    server = create_server(make_session_factory(engine))
    async def run():
        names = {tool.name for tool in await server.list_tools()}
        assert names == {"list_devices", "get_metrics", "get_incident_history", "get_http_status", "get_tls_certificate"}
        result = await server.call_tool("list_devices", {})
        assert str(did) in result.content[0].text and str(bid) not in result.content[0].text
        result = await server.call_tool("get_metrics", {"device_id": did})
        assert result.structured_content["device_id"] == did
        try:
            await server.call_tool("get_metrics", {"device_id": bid})
        except Exception as exc:
            assert "not authorized" in str(exc)
            return
        assert False, "unauthorized device must be rejected"
    asyncio.run(run())


def test_mcp_http_requires_token(monkeypatch, tmp_path):
    import importlib
    monkeypatch.setenv("MONITOR_DATABASE_URL", "sqlite:///" + str(tmp_path / "mcp.db"))
    monkeypatch.setenv("MONITOR_MCP_TOKEN", "mcp-test-token")
    from services.monitoring import mcp_app
    importlib.reload(mcp_app)
    api = TestClient(mcp_app.app)
    assert api.get("/mcp").status_code == 401
    assert api.get("/mcp", headers={"Authorization": "Bearer wrong"}).status_code == 401
