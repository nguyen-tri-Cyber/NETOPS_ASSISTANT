"""Database operations shared by API and scheduler."""
from datetime import timedelta
from sqlalchemy import select, update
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


def next_check_time(scheduled_at, interval_seconds, finished_at):
    """Keep the original phase and skip missed slots instead of catching up."""
    scheduled_at = utc_timestamp(scheduled_at)
    interval = timedelta(seconds=interval_seconds)
    slots = max(1, (utc_timestamp(finished_at) - scheduled_at) // interval + 1)
    return scheduled_at + slots * interval


def save_check(session, device: Device, result, *, started_at=None, scheduled_at=None, lease_until=None):
    finished = utcnow()
    checked = started_at or finished
    check = CheckResult(device_id=device.id, checked_at=checked, ok=result.ok,
                        latency_ms=result.latency_ms, http_status=result.http_status,
                        cert_expires_at=result.cert_expires_at, error_code=result.error_code, detail=result.detail)
    session.add(check)
    if result.latency_ms is not None:
        session.add(Metric(device_id=device.id, measured_at=checked, name="latency", value=result.latency_ms, unit="ms"))
    check_duration_ms = getattr(result, "check_duration_ms", None)
    if check_duration_ms is not None:
        session.add(Metric(device_id=device.id, measured_at=checked, name="check_duration", value=check_duration_ms, unit="ms"))
    for field, unit in (('packets_sent','packets'), ('echo_replies','packets'),
                        ('icmp_no_reply_percent','%'), ('sample_complete','bool')):
        value = getattr(result, field, None)
        if value is not None:
            name = field if field.startswith('icmp_') else 'icmp_' + field
            session.add(Metric(device_id=device.id, measured_at=checked, name=name, value=float(value), unit=unit))
    device.status = "online" if result.ok else "offline"
    if scheduled_at is not None:
        # A configuration edit or a newer claim must not be overwritten by an old lease.
        session.execute(update(Device).where(Device.id == device.id, Device.next_check_at == lease_until)
                        .values(next_check_at=next_check_time(scheduled_at, device.interval_seconds, finished)))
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
