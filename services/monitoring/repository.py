"""Database operations shared by API and scheduler."""
from datetime import timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from services.monitoring.models import Device, CheckResult, Metric, AuditLog, utcnow, utc_timestamp


def add_device(session, data, actor: str) -> Device:
    device = Device(**data.model_dump())
    session.add(device)
    session.flush()
    session.add(AuditLog(actor=actor, action="device.create", object_type="device", object_id=device.id,
                         detail={"name": device.name, "host": device.host, "authorized": device.authorized,
                                 "target_scope": device.target_scope, "target_category": device.target_category,
                                 "target_kind": device.target_kind}))
    session.commit()
    return device


def save_check(session, device: Device, result):
    checked = utcnow()
    check = CheckResult(device_id=device.id, checked_at=checked, ok=result.ok,
                        latency_ms=result.latency_ms, http_status=result.http_status,
                        cert_expires_at=result.cert_expires_at, error_code=result.error_code, detail=result.detail)
    session.add(check)
    if result.latency_ms is not None:
        session.add(Metric(device_id=device.id, measured_at=checked, name="latency", value=result.latency_ms, unit="ms"))
    device.status = "online" if result.ok else "offline"
    device.next_check_at = checked + timedelta(seconds=device.interval_seconds)
    from services.monitoring.incidents import process_check
    process_check(session, device, check)
    session.commit()
    return check


def serialize_device(device):
    return {key: utc_timestamp(getattr(device, key)) for key in ("id", "name", "host", "service_type", "target_scope", "target_category", "target_kind", "port", "path",
            "interval_seconds", "timeout_seconds", "enabled", "authorized", "status", "next_check_at", "created_at")}


def serialize_check(check):
    return {key: utc_timestamp(getattr(check, key)) for key in ("id", "device_id", "checked_at", "ok", "latency_ms", "http_status",
            "cert_expires_at", "error_code", "detail")}
