"""Production portal and monitoring API."""
import os
import secrets
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, StreamingResponse
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import Device, CheckResult, Metric, AuditLog, Incident, Notification, utcnow, utc_timestamp
from services.monitoring.incidents import serialize_incident
from services.monitoring.evidence import device_evidence, classify_evidence
from shared.contracts import sse, SSE_HEADERS
from shared.target_classification import TargetCategory, TargetKind
import json
import httpx
from services.monitoring.schemas import DeviceInput
from services.monitoring.repository import add_device, save_check, serialize_device, serialize_check
from services.monitoring.probe import probe
from services.frontend.portal_routes import install_portal, portal_html
from services.monitoring.auth import Accounts, ROLES
from services.monitoring.product_api import install_product_api
from services.monitoring.intelligence import install_intelligence
from services.monitoring.rate_limit import consume
from services.monitoring.operations import install_operations
from services.monitoring.snmp_api import install_snmp_api
from services.monitoring.discovery_api import install_discovery_api
from services.monitoring.identity_guard import advance_identity, probe_allowed
from services.monitoring.lab_api import install_lab_api
from services.agent.llm_client import LLMGatewayError


PORTAL_CSP = (
    "default-src 'none'; base-uri 'none'; object-src 'none'; "
    "frame-ancestors 'none'; form-action 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'"
)


def build_diagnosis_prompt(evidence: dict, assessment: dict) -> str:
    """Bound redacted measurements to the AI gateway's 2,000-char contract."""
    safe = {"service_type": evidence["service_type"], "measured_status": evidence["measured_status"],
            "checks": evidence["checks"][:3], "incidents": evidence["incidents"][:2]}
    instruction = ("Phân tích bằng tiếng Việt. Chỉ assessment.confirmed là sự thật đã đo. "
                   "Nêu giả thuyết riêng, dữ liệu còn thiếu; không khẳng định root cause chưa kiểm chứng. "
                   "Không đề xuất tự sửa cấu hình. Dữ liệu: ")
    prompt = instruction + json.dumps({"assessment": assessment, "evidence": safe},
                                      ensure_ascii=False, separators=(",", ":"))
    if len(prompt) > 2000:
        raise ValueError("Diagnosis evidence exceeds Gateway contract")
    return prompt


def create_app(engine=None):
    db_engine = engine or make_engine()
    sessions = make_session_factory(db_engine)
    accounts = Accounts(sessions)
    monitor_mode = os.environ.get("MONITOR_MODE", "production").lower()
    if monitor_mode != "production":
        raise RuntimeError("MONITOR_MODE must be production")
    app = FastAPI(title="NetOps Monitoring V2", version="2.0", openapi_url=None)
    install_portal(app)

    def get_session():
        with sessions() as session:
            yield session

    def rate_limit(key):
        limit = int(os.environ.get("MONITOR_RATE_LIMIT_PER_MINUTE", "120"))
        if not 1 <= limit <= 10000:
            raise HTTPException(503, "Invalid rate limit configuration")
        consume(sessions, 'api:' + key, limit)

    def identity(authorization: str | None, minimum: str, request: Request):
        def limit_failure():
            ip = request.client.host if request.client else 'unknown'
            consume(sessions, 'unauthorized:' + ip, 30)

        if not authorization and request.cookies.get('netops_session'):
            try:
                principal = accounts.authenticate(request)
            except HTTPException as error:
                if error.status_code == 401:
                    limit_failure()
                raise
            if ROLES[principal.role] < ROLES[minimum]:
                raise HTTPException(403, 'Insufficient role')
            request.state.principal = principal
            rate_limit('user:'+principal.username)
            return principal.username
        if not authorization:
            limit_failure()
            raise HTTPException(401, 'Vui lòng đăng nhập.', headers={'WWW-Authenticate':'Bearer'})
        configured = [(role, os.environ.get(f"MONITOR_{role.upper()}_TOKEN", ""))
                      for role in ("admin", "operator", "viewer")]
        available = [(role, token) for role, token in configured if token]
        if not available or not configured[0][1]:
            raise HTTPException(503, "MONITOR_ADMIN_TOKEN is required")
        if len({token for _, token in available}) != len(available):
            raise HTTPException(503, "Role tokens must be unique")
        matched = next((role for role, token in available
                        if authorization and secrets.compare_digest(authorization, f"Bearer {token}")), None)
        if matched is None:
            limit_failure()
            raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
        rate_limit(matched)
        if {"viewer": 0, "operator": 1, "admin": 2}[matched] < {"viewer": 0, "operator": 1, "admin": 2}[minimum]:
            raise HTTPException(403, "Insufficient role")
        return matched

    def admin(request: Request, authorization: str | None = Header(default=None)):
        return identity(authorization, "admin", request)

    def operator(request: Request, authorization: str | None = Header(default=None)):
        return identity(authorization, "operator", request)

    def viewer(request: Request, authorization: str | None = Header(default=None)):
        return identity(authorization, "viewer", request)

    accounts.install(app, get_session, admin)
    install_product_api(app, get_session, viewer, operator)
    install_intelligence(app, get_session, operator)
    install_operations(app, get_session, admin, operator, viewer)
    install_snmp_api(app, get_session, viewer, admin)
    install_discovery_api(app, get_session, viewer, admin)
    install_lab_api(app, get_session, viewer, admin)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "monitoring", "mode": monitor_mode}

    @app.get("/", response_class=HTMLResponse)
    def dashboard():
        return HTMLResponse(portal_html(), headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": PORTAL_CSP,
        })

    @app.get("/api/v2/session")
    def session_info(request: Request, actor: str = Depends(viewer)):
        principal = getattr(request.state, 'principal', None)
        if principal:
            return {"role": principal.role, "mode": monitor_mode, "username": principal.username, "csrf_token": principal.csrf_token}
        return {"role": actor, "mode": monitor_mode}

    @app.get("/api/v2/devices")
    def list_devices(target_category: TargetCategory | None = None, target_kind: TargetKind | None = None,
                     session: Session = Depends(get_session), actor: str = Depends(viewer)):
        query = select(Device)
        if target_category:
            query = query.where(Device.target_category == target_category)
        if target_kind:
            query = query.where(Device.target_kind == target_kind)
        return [serialize_device(x) for x in session.scalars(query.order_by(Device.id)).all()]

    @app.post("/api/v2/devices", status_code=201)
    def create_device(data: DeviceInput, session: Session = Depends(get_session), actor: str = Depends(admin)):
        try:
            return serialize_device(add_device(session, data, actor))
        except IntegrityError:
            session.rollback()
            raise HTTPException(409, "Device name already exists")

    @app.get("/api/v2/devices/{device_id}")
    def get_device(device_id: int, session: Session = Depends(get_session), actor: str = Depends(viewer)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        return serialize_device(device)

    @app.put("/api/v2/devices/{device_id}")
    def update_device(device_id: int, data: DeviceInput, session: Session = Depends(get_session), actor: str = Depends(admin)):
        device = session.scalar(select(Device).where(Device.id == device_id).with_for_update())
        if not device:
            raise HTTPException(404, "Device not found")
        changed_target = any(getattr(device, key) != getattr(data, key) for key in
                             ('host', 'service_type', 'target_scope', 'port', 'path', 'timeout_seconds'))
        restarted = (data.enabled and not device.enabled) or (data.authorized and not device.authorized)
        values = data.model_dump()
        if not {'target_category', 'target_kind'}.intersection(data.model_fields_set):
            values.pop('target_category')
            values.pop('target_kind')
        for key, value in values.items():
            setattr(device, key, value)
        try:
            if changed_target or restarted:
                advance_identity(session, device)
            session.add(AuditLog(actor=actor, action="device.update", object_type="device", object_id=device_id,
                                 detail={"name": device.name, "authorized": device.authorized,
                                         "target_scope": device.target_scope, "target_category": device.target_category,
                                         "target_kind": device.target_kind}))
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
    async def check_device(device_id: int, session: Session = Depends(get_session), actor: str = Depends(operator)):
        device = session.get(Device, device_id)
        if not device:
            raise HTTPException(404, "Device not found")
        if not device.authorized or not device.enabled:
            raise HTTPException(403, "Device is not authorized or enabled")
        if not probe_allowed(session, device):
            raise HTTPException(409, 'Định danh đã thay đổi hoặc xung đột; quản trị viên cần xác nhận lại trong Kiểm kê thiết bị.')
        started = utcnow()
        result = await probe(device)
        if result.error_code == "TARGET_REJECTED" and device.target_scope == "network":
            save_check(session, device, result, started_at=started)
            raise HTTPException(403, result.detail or "Target is outside allowed networks or invalid")
        check = save_check(session, device, result, started_at=started)
        if check is None:
            raise HTTPException(409, 'Kết quả đã cũ hoặc định danh thay đổi trong khi đo; kết quả không được áp dụng.')
        return serialize_check(check)

    @app.get("/api/v2/devices/{device_id}/checks")
    def list_checks(device_id: int, limit: int = 100, before_id: int | None = Query(None, ge=1), session: Session = Depends(get_session), actor: str = Depends(viewer)):
        if not session.get(Device, device_id):
            raise HTTPException(404, "Device not found")
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(CheckResult).where(CheckResult.device_id == device_id,
                               CheckResult.id < before_id if before_id else True)
                               .order_by(CheckResult.id.desc()).limit(limit)).all()
        return [serialize_check(x) for x in rows]

    @app.get("/api/v2/devices/{device_id}/metrics")
    def list_metrics(device_id: int, limit: int = 100, before_id: int | None = Query(None, ge=1), session: Session = Depends(get_session), actor: str = Depends(viewer)):
        if not session.get(Device, device_id):
            raise HTTPException(404, "Device not found")
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(Metric).where(Metric.device_id == device_id,
                               Metric.id < before_id if before_id else True)
                               .order_by(Metric.id.desc()).limit(limit)).all()
        return [{"id": x.id, "device_id": x.device_id, "measured_at": utc_timestamp(x.measured_at),
                 "name": x.name, "value": x.value, "unit": x.unit} for x in rows]

    @app.get("/api/v2/incidents")
    def list_incidents(open_only: bool = False, limit: int = 100,
                       before_id: int | None = Query(None, ge=1),
                       target_category: TargetCategory | None = None, target_kind: TargetKind | None = None,
                       session: Session = Depends(get_session), actor: str = Depends(viewer)):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        query = select(Incident)
        if target_category or target_kind:
            query = query.join(Device, Incident.device_id == Device.id)
            if target_category:
                query = query.where(Device.target_category == target_category)
            if target_kind:
                query = query.where(Device.target_kind == target_kind)
        if before_id:
            query = query.where(Incident.id < before_id)
        if open_only:
            query = query.where(Incident.is_open)
        return [serialize_incident(x) for x in session.scalars(query.order_by(Incident.id.desc()).limit(limit)).all()]

    @app.post("/api/v2/incidents/{incident_id}/acknowledge")
    def acknowledge(incident_id: int, session: Session = Depends(get_session), actor: str = Depends(operator)):
        incident = session.scalar(select(Incident).where(Incident.id == incident_id).with_for_update())
        if not incident:
            raise HTTPException(404, "Incident not found")
        if incident.superseded_at:
            raise HTTPException(409, 'Sự cố thuộc định danh cũ.')
        if incident.acknowledged_at is None:
            incident.acknowledged_at = utcnow()
            incident.acknowledged_by = actor
            session.add(AuditLog(actor=actor, action="incident.acknowledge", object_type="incident",
                                 object_id=incident_id, detail={}))
            session.commit()
        return serialize_incident(incident)

    @app.get("/api/v2/notifications")
    def list_notifications(limit: int = 100, before_id: int | None = Query(None, ge=1),
                           target_category: TargetCategory | None = None, target_kind: TargetKind | None = None,
                           session: Session = Depends(get_session), actor: str = Depends(viewer)):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        query = select(Notification)
        if target_category or target_kind:
            query = query.join(Incident, Notification.incident_id == Incident.id).join(Device, Incident.device_id == Device.id)
            if target_category:
                query = query.where(Device.target_category == target_category)
            if target_kind:
                query = query.where(Device.target_kind == target_kind)
        rows = session.scalars(query.where(Notification.id < before_id if before_id else True)
                               .order_by(Notification.id.desc()).limit(limit)).all()
        metadata = {nid: {'device_id':did, 'target_category':category, 'target_kind':kind}
            for nid, did, category, kind in session.execute(
                select(Notification.id, Device.id, Device.target_category, Device.target_kind)
                .join(Incident, Notification.incident_id == Incident.id).join(Device, Incident.device_id == Device.id)
                .where(Notification.id.in_([row.id for row in rows])))}
        return [{"id": x.id, "incident_id": x.incident_id, "event": x.event, "channel": x.channel,
                 **metadata.get(x.id, {}),
                 "status": x.status, "attempts": x.attempts, "created_at": utc_timestamp(x.created_at), "sent_at": utc_timestamp(x.sent_at),
                 "next_attempt_at": utc_timestamp(x.next_attempt_at), "last_error": x.last_error,
                 "delivered_count": sum(v == 'sent' for v in (x.deliveries or {}).values())}
                for x in rows]

    @app.get("/api/v2/audit")
    def list_audit(limit: int = 100, before_id: int | None = Query(None, ge=1), session: Session = Depends(get_session), actor: str = Depends(admin)):
        if not 1 <= limit <= 500:
            raise HTTPException(422, "limit must be 1..500")
        rows = session.scalars(select(AuditLog).where(AuditLog.id < before_id if before_id else True)
                               .order_by(AuditLog.id.desc()).limit(limit)).all()
        return [{"id": x.id, "occurred_at": utc_timestamp(x.occurred_at), "actor": x.actor, "action": x.action,
                 "object_type": x.object_type, "object_id": x.object_id, "detail": x.detail} for x in rows]

    @app.get("/api/v2/devices/{device_id}/evidence")
    def get_evidence(device_id: int, session: Session = Depends(get_session), actor: str = Depends(viewer)):
        try:
            evidence = device_evidence(session, device_id)
        except ValueError:
            raise HTTPException(404, "Authorized device not found")
        return {"evidence": evidence, "assessment": classify_evidence(evidence)}

    @app.post("/api/v2/devices/{device_id}/diagnose")
    async def diagnose(device_id: int, request: Request, session: Session = Depends(get_session), actor: str = Depends(operator)):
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
                    if health.json().get("mode") not in ("gemini", "zoho"):
                        raise ValueError("Real provider required")
                    from services.agent.grounding import build_grounding, guard_answer, GROUNDING_INSTRUCTION
                    from services.agent.llm_client import stream_answer
                    from shared.contracts import ToolResult
                    grounding = build_grounding({'selected_device':evidence}, [])
                    yield sse('tool_result', {'call_id':'grounding', 'name':'evidence_references', 'ok':True,
                        'simulated':False, 'data':grounding, 'source':'agent.evidence_guard'})
                    result = ToolResult(name='monitoring_evidence', ok=True, simulated=False,
                        data={'selected_device':evidence, 'grounding':grounding})
                    chunks = stream_answer(client, GROUNDING_INSTRUCTION + 'Phân tích thiết bị đã chọn.', [result], request)
                    async for chunk in guard_answer(chunks, grounding):
                        yield sse(chunk['event'], chunk['data'])
                    yield sse('done', {'status':'ok'})
            except (httpx.HTTPError, ValueError, LLMGatewayError):
                yield sse("error", {"code": "LLM_UNAVAILABLE", "message": "AI unavailable; measured evidence remains available."})
                yield sse("done", {"status": "error"})

        return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)

    from services.monitoring.agent_approvals import install_agent_approvals
    install_agent_approvals(app, get_session, admin, accounts, sessions)
    return app


def _default_app():
    try:
        return create_app()
    except RuntimeError:
        # Importable for tooling; startup fails until a database URL is supplied.
        @asynccontextmanager
        async def require_database(app):
            raise RuntimeError("MONITOR_DATABASE_URL is required")
            yield
        return FastAPI(lifespan=require_database, openapi_url=None)


app = _default_app()
