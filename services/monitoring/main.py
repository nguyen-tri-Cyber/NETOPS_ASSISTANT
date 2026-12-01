"""V2 API. The Chapter 7 services remain separate and unchanged."""
import os
import secrets
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.responses import HTMLResponse, StreamingResponse
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import Device, CheckResult, Metric, AuditLog, Incident, Notification, utcnow
from services.monitoring.incidents import serialize_incident
from services.monitoring.evidence import device_evidence, classify_evidence
from shared.contracts import sse, SSE_HEADERS
import json
import httpx
from services.monitoring.schemas import DeviceInput
from services.monitoring.repository import add_device, save_check, serialize_device, serialize_check
from services.monitoring.probe import probe


def create_app(engine=None):
    db_engine = engine or make_engine()
    sessions = make_session_factory(db_engine)
    app = FastAPI(title="NetOps Monitoring V2", version="2.0")

    def get_session():
        with sessions() as session:
            yield session

    def admin(authorization: str | None = Header(default=None)):
        token = os.environ.get("MONITOR_ADMIN_TOKEN", "")
        if not token:
            raise HTTPException(503, "MONITOR_ADMIN_TOKEN is required")
        if not authorization or not secrets.compare_digest(authorization, f"Bearer {token}"):
            raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
        return "admin"

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "monitoring", "mode": "real"}

    @app.get("/", response_class=HTMLResponse)
    def dashboard():
        return Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")

    @app.get("/api/v2/devices")
    def list_devices(session: Session = Depends(get_session), actor: str = Depends(admin)):
        return [serialize_device(x) for x in session.scalars(select(Device).order_by(Device.id)).all()]

    @app.post("/api/v2/devices", status_code=201)
    def create_device(data: DeviceInput, session: Session = Depends(get_session), actor: str = Depends(admin)):
        try:
            return serialize_device(add_device(session, data, actor))
        except IntegrityError:
            session.rollback()
            raise HTTPException(409, "Device name already exists")

    @app.get("/api/v2/devices/{device_id}")
    def get_device(device_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        return serialize_device(device)

    @app.put("/api/v2/devices/{device_id}")
    def update_device(device_id: int, data: DeviceInput, session: Session = Depends(get_session), actor: str = Depends(admin)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        for key, value in data.model_dump().items():
            setattr(device, key, value)
        session.add(AuditLog(actor=actor, action="device.update", object_type="device", object_id=device_id,
                             detail={"name": device.name, "authorized": device.authorized}))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(409, "Device name already exists")
        return serialize_device(device)

    @app.delete("/api/v2/devices/{device_id}", status_code=204)
    def delete_device(device_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        session.delete(device)
        session.add(AuditLog(actor=actor, action="device.delete", object_type="device", object_id=device_id,
                             detail={"name": device.name}))
        session.commit()

    @app.post("/api/v2/devices/{device_id}/check")
    async def check_device(device_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        if not device.authorized or not device.enabled:
            raise HTTPException(403, "Device is not authorized or enabled")
        result = await probe(device)
        if result.error_code == "TARGET_REJECTED":
            raise HTTPException(403, "Target is outside allowed networks or invalid")
        return serialize_check(save_check(session, device, result))

    @app.get("/api/v2/devices/{device_id}/checks")
    def list_checks(device_id: int, limit: int = 100, session: Session = Depends(get_session), actor: str = Depends(admin)):
        if not session.get(Device, device_id):
            raise HTTPException(404, "Device not found")
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(CheckResult).where(CheckResult.device_id == device_id)
                               .order_by(CheckResult.id.desc()).limit(limit)).all()
        return [serialize_check(x) for x in rows]

    @app.get("/api/v2/devices/{device_id}/metrics")
    def list_metrics(device_id: int, limit: int = 100, session: Session = Depends(get_session), actor: str = Depends(admin)):
        if not session.get(Device, device_id):
            raise HTTPException(404, "Device not found")
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(Metric).where(Metric.device_id == device_id)
                               .order_by(Metric.id.desc()).limit(limit)).all()
        return [{"id": x.id, "device_id": x.device_id, "measured_at": x.measured_at,
                 "name": x.name, "value": x.value, "unit": x.unit} for x in rows]

    @app.get("/api/v2/incidents")
    def list_incidents(open_only: bool = False, limit: int = 100,
                       session: Session = Depends(get_session), actor: str = Depends(admin)):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        query = select(Incident)
        if open_only:
            query = query.where(Incident.recovered_at.is_(None))
        return [serialize_incident(x) for x in session.scalars(query.order_by(Incident.id.desc()).limit(limit)).all()]

    @app.post("/api/v2/incidents/{incident_id}/acknowledge")
    def acknowledge(incident_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        incident = session.get(Incident, incident_id)
        if not incident:
            raise HTTPException(404, "Incident not found")
        if incident.acknowledged_at is None:
            incident.acknowledged_at = utcnow()
            incident.acknowledged_by = actor
            session.add(AuditLog(actor=actor, action="incident.acknowledge", object_type="incident",
                                 object_id=incident_id, detail={}))
            session.commit()
        return serialize_incident(incident)

    @app.get("/api/v2/notifications")
    def list_notifications(limit: int = 100, session: Session = Depends(get_session), actor: str = Depends(admin)):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(Notification).order_by(Notification.id.desc()).limit(limit)).all()
        return [{"id": x.id, "incident_id": x.incident_id, "event": x.event, "channel": x.channel,
                 "status": x.status, "attempts": x.attempts, "created_at": x.created_at, "sent_at": x.sent_at}
                for x in rows]

    @app.get("/api/v2/devices/{device_id}/evidence")
    def get_evidence(device_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        try:
            evidence = device_evidence(session, device_id)
        except ValueError:
            raise HTTPException(404, "Authorized device not found")
        return {"evidence": evidence, "assessment": classify_evidence(evidence)}

    @app.post("/api/v2/devices/{device_id}/diagnose")
    async def diagnose(device_id: int, session: Session = Depends(get_session), actor: str = Depends(admin)):
        try:
            evidence = device_evidence(session, device_id)
        except ValueError:
            raise HTTPException(404, "Authorized device not found")
        assessment = classify_evidence(evidence)
        gateway = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8001").rstrip("/")

        async def events():
            yield sse("evidence", {"evidence": evidence, "assessment": assessment})
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=3), trust_env=False) as client:
                    health = await client.get(gateway + "/health", timeout=3)
                    health.raise_for_status()
                    if health.json().get("mode") != "gemini":
                        raise ValueError("Gateway is not in Gemini mode")
                    prompt = ("Phân tích bằng tiếng Việt. Chỉ các mục assessment.confirmed là sự thật đã đo. "
                              "Nêu nguyên nhân tiềm năng ở mục giả thuyết, không khẳng định root cause chưa kiểm chứng. "
                              "Nêu dữ liệu thiếu. Không đề xuất tự sửa cấu hình. Dữ liệu: "
                              + json.dumps({"assessment": assessment, "evidence": evidence}, ensure_ascii=False))
                    async with client.stream("POST", gateway + "/v1/answer",
                                             json={"question": prompt, "results": []}) as response:
                        response.raise_for_status()
                        async for chunk in response.aiter_text():
                            yield chunk
            except (httpx.HTTPError, ValueError):
                yield sse("error", {"code": "LLM_UNAVAILABLE", "message": "Gemini unavailable; measured evidence remains available."})
                yield sse("done", {"status": "error"})

        return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)

    return app


def _default_app():
    try:
        return create_app()
    except RuntimeError:
        # Importable for tooling; startup fails until a database URL is supplied.
        app = FastAPI()
        @app.on_event("startup")
        def require_database():
            raise RuntimeError("MONITOR_DATABASE_URL is required")
        return app


app = _default_app()
