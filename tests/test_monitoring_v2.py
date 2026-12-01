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
