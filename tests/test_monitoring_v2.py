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
    assert api.get("/health").json()["mode"] == "production"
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


def test_rbac_and_rate_limit(monkeypatch):
    api, engine = client(monkeypatch)
    monkeypatch.setenv("MONITOR_OPERATOR_TOKEN", "operator-test")
    monkeypatch.setenv("MONITOR_VIEWER_TOKEN", "viewer-test")
    viewer = {"Authorization": "Bearer viewer-test"}
    operator = {"Authorization": "Bearer operator-test"}
    data = {"name": "RBAC lab", "host": "127.0.0.1", "service_type": "tcp", "port": 1, "authorized": True}
    assert api.get("/api/v2/devices", headers=viewer).status_code == 200
    assert api.post("/api/v2/devices", json=data, headers=viewer).status_code == 403
    assert api.post("/api/v2/devices", json=data, headers=operator).status_code == 403
    did = api.post("/api/v2/devices", json=data, headers=headers()).json()["id"]
    assert api.post(f"/api/v2/devices/{did}/check", headers=viewer).status_code == 403
    assert api.post(f"/api/v2/devices/{did}/check", headers=operator).status_code == 200
    assert api.get("/api/v2/audit", headers=operator).status_code == 403
    assert api.get("/api/v2/audit", headers=headers()).status_code == 200
    monkeypatch.setenv("MONITOR_RATE_LIMIT_PER_MINUTE", "2")
    limited, _ = client(monkeypatch)
    assert limited.get("/api/v2/devices", headers=viewer).status_code == 200
    assert limited.get("/api/v2/devices", headers=viewer).status_code == 200
    assert limited.get("/api/v2/devices", headers=viewer).status_code == 429


def test_lab_dns_fault_and_recovery_are_real_udp_queries(monkeypatch, tmp_path):
    import asyncio
    import socketserver
    from labs.v2_lab import control, fault_dns
    from services.monitoring.schemas import DeviceInput
    monkeypatch.setenv("LAB_MODE", "1")
    monkeypatch.setattr(control, "STATE", tmp_path / "mode.json")
    server = socketserver.ThreadingUDPServer(("127.0.0.1", 0), fault_dns.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    device = Device(**DeviceInput(name="DNS lab", host="127.0.0.1", service_type="dns",
                                  port=server.server_address[1], path="/lab.test", authorized=True).model_dump())
    try:
        assert asyncio.run(probe(device)).ok is True
        control.set_fault("dns", "nxdomain")
        failed = asyncio.run(probe(device))
        assert failed.ok is False and failed.error_code == "DNS_RCODE_3"
        control.set_fault("dns", "ok")
        assert asyncio.run(probe(device)).ok is True
    finally:
        server.shutdown()


def test_fault_injection_requires_lab_mode(monkeypatch, tmp_path):
    from labs.v2_lab import control
    monkeypatch.delenv("LAB_MODE", raising=False)
    monkeypatch.setattr(control, "STATE", tmp_path / "mode.json")
    import pytest
    with pytest.raises(RuntimeError):
        control.set_fault("web", "503")


def test_mode_is_explicit_and_validated(monkeypatch):
    monkeypatch.setenv("MONITOR_MODE", "lab")
    api, engine = client(monkeypatch)
    assert api.get("/health").json()["mode"] == "lab"
    monkeypatch.setenv("MONITOR_MODE", "mock")
    from services.monitoring.main import create_app
    import pytest
    with pytest.raises(RuntimeError):
        create_app(engine)


def test_lab_packet_loss_uses_fixed_netem_profiles(monkeypatch, tmp_path):
    from labs.v2_lab import control
    import pytest

    calls = []
    monkeypatch.setenv("LAB_MODE", "1")
    monkeypatch.setenv("LAB_NETEM", "1")
    monkeypatch.setattr(control, "STATE", tmp_path / "mode.json")
    monkeypatch.setattr(control.subprocess, "run", lambda args, **kwargs: calls.append(args))
    control.set_fault("loss", "50")
    assert calls == [["tc", "qdisc", "replace", "dev", "eth0", "root", "netem", "loss", "50%"]]
    assert control.current()["loss"] == "50"
    control.set_fault("loss", "ok")
    assert calls[-1] == ["tc", "qdisc", "del", "dev", "eth0", "root"]
    with pytest.raises(ValueError):
        control.set_fault("loss", "100; id")


def test_lab_tls_profile_requires_lab_mode(monkeypatch, tmp_path):
    from labs.v2_lab import control
    import pytest

    monkeypatch.setattr(control, "STATE", tmp_path / "mode.json")
    monkeypatch.delenv("LAB_MODE", raising=False)
    with pytest.raises(RuntimeError):
        control.set_fault("tls", "expired")
    monkeypatch.setenv("LAB_MODE", "1")
    control.set_fault("tls", "expired")
    assert control.current()["tls"] == "expired"


def test_tls_certificate_error_is_not_allowlist_rejection(monkeypatch):
    import asyncio
    import ssl
    from services.monitoring import probe as probe_module
    from services.monitoring.schemas import DeviceInput

    def expired(*args):
        raise ssl.SSLCertVerificationError("certificate has expired")

    monkeypatch.setattr(probe_module, "_http_or_tls", expired)
    device = Device(**DeviceInput(name="TLS test", host="127.0.0.1", service_type="tls",
                                  port=8443, authorized=True).model_dump())
    result = asyncio.run(probe(device))
    assert result.ok is False and result.error_code == "TLS_CERT_INVALID"


def test_diagnosis_prompt_fits_gateway_contract_and_keeps_measured_status():
    from services.monitoring.main import build_diagnosis_prompt
    from shared.contracts import AnswerRequest

    evidence = {"device_id": 1, "alias": "device-1", "service_type": "http", "measured_status": "offline",
                "checks": [{"at": "2026-12-01T12:00:00+00:00", "ok": False, "latency_ms": 2.1,
                            "http_status": 503, "error_code": "HTTP_STATUS", "cert_expires_at": None} for _ in range(10)],
                "incidents": [{"id": i, "severity": "warning", "opened_at": "2026-12-01T12:00:00+00:00",
                               "recovered_at": None} for i in range(5)]}
    assessment = {"confirmed": ["HTTP status 503"], "hypotheses": [], "missing": ["Root cause unknown"]}
    prompt = build_diagnosis_prompt(evidence, assessment)
    AnswerRequest(question=prompt, results=[])
    assert "HTTP_STATUS" in prompt and "503" in prompt and "offline" in prompt
    assert len(prompt) <= 2000


def test_notify_default_client_forces_ipv4_unless_disabled(monkeypatch):
    from services.monitoring import notify
    import httpx

    calls = []
    monkeypatch.setattr(notify.httpx, "AsyncHTTPTransport", lambda **kw: ("transport", kw))
    monkeypatch.setattr(notify.httpx, "AsyncClient", lambda **kw: calls.append(kw) or kw)

    monkeypatch.delenv("TELEGRAM_FORCE_IPV4", raising=False)
    notify._default_client()
    assert calls[-1]["timeout"] == 10.0
    assert calls[-1]["trust_env"] is False
    assert calls[-1]["transport"] == ("transport", {"local_address": "0.0.0.0"})

    monkeypatch.setenv("TELEGRAM_FORCE_IPV4", "0")
    notify._default_client()
    assert "transport" not in calls[-1]


def test_compose_telegram_env_wired_to_api_worker_and_notify():
    from pathlib import Path
    import re

    root = Path(__file__).resolve().parents[1]
    for compose_name in ("compose.product.yaml", "compose.monitoring.yaml"):
        text = (root / compose_name).read_text(encoding="utf-8")
        for service in ("monitor-api", "monitor-worker", "monitor-notify"):
            match = re.search(rf"^  {service}:\r?\n(.*?)(?=^  \S|\Z)", text, re.MULTILINE | re.DOTALL)
            assert match, f"{service} missing in {compose_name}"
            block = match.group(1)
            assert "TELEGRAM_BOT_TOKEN:" in block, f"TELEGRAM_BOT_TOKEN missing in {compose_name}:{service}"
            assert "TELEGRAM_CHAT_ID:" in block, f"TELEGRAM_CHAT_ID missing in {compose_name}:{service}"


def test_telegram_notification_formats_opened_http_503_and_recovered_messages(monkeypatch):
    import asyncio
    import json
    from types import SimpleNamespace
    import httpx
    from services.monitoring.db import make_session_factory
    from services.monitoring.models import Device
    from services.monitoring.notify import send_pending
    from services.monitoring.repository import save_check

    _, engine = client(monkeypatch)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-only-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    sessions = make_session_factory(engine)
    with sessions() as session:
        device = Device(name="LMS <Server>", host="127.0.0.1", service_type="http", port=8080, authorized=True)
        session.add(device)
        session.commit()
        for _ in range(3):
            save_check(session, device, SimpleNamespace(
                ok=False, latency_ms=2.0, http_status=503, cert_expires_at=None, error_code="HTTP_STATUS", detail=None
            ))
        for _ in range(2):
            save_check(session, device, SimpleNamespace(
                ok=True, latency_ms=1.5, http_status=200, cert_expires_at=None, error_code=None, detail=None
            ))

    payloads = []
    def responder(request):
        payloads.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"ok": True})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as mock_client:
            assert await send_pending(sessions, mock_client) == 2

    asyncio.run(run())
    assert len(payloads) == 2
    assert all(p["parse_mode"] == "HTML" for p in payloads)
    assert payloads[0]["text"] == "\n".join([
        "🔴 <b>PHÁT HIỆN SỰ CỐ</b>",
        "Thiết bị: LMS &lt;Server&gt;",
        "Trạng thái: Không khả dụng",
        "Lỗi: HTTP 503",
        "Kiểm tra thất bại: 3 lần liên tiếp",
        "Vui lòng kiểm tra hệ thống.",
    ])
    assert payloads[1]["text"] == "\n".join([
        "🟢 <b>DỊCH VỤ ĐÃ PHỤC HỒI</b>",
        "Thiết bị: LMS &lt;Server&gt;",
        "Trạng thái: Hoạt động bình thường",
        "Kiểm tra thành công: 2 lần liên tiếp",
    ])


def test_telegram_notification_formats_tcp_error_code(monkeypatch):
    from types import SimpleNamespace
    from services.monitoring.db import make_session_factory
    from services.monitoring.models import Device, Incident, Notification
    from services.monitoring.notify import format_notification_text
    from services.monitoring.repository import save_check
    from sqlalchemy import select

    _, engine = client(monkeypatch)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-only-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "test-chat")
    sessions = make_session_factory(engine)
    with sessions() as session:
        device = Device(name="Core Switch", host="127.0.0.1", service_type="tcp", port=1, authorized=True)
        session.add(device)
        session.commit()
        for _ in range(3):
            save_check(session, device, SimpleNamespace(
                ok=False, latency_ms=1.0, http_status=None, cert_expires_at=None, error_code="TCP_UNAVAILABLE", detail=None
            ))
        note = session.scalar(select(Notification))
        incident = session.get(Incident, note.incident_id)
        text = format_notification_text(session, note, incident, device)
        assert "Lỗi: Không kết nối được TCP (TCP_UNAVAILABLE)" in text
