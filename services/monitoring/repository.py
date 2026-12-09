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
    # Snapshot the probed configuration before refreshing the ORM identity map.
    fields = ('host', 'service_type', 'port', 'path', 'timeout_seconds', 'target_scope', 'identity_revision')
    expected = tuple(getattr(device, key) for key in fields)
    with session.no_autoflush:
        current = session.scalar(select(Device).where(Device.id == device.id)
                                 .with_for_update().execution_options(populate_existing=True))
    if current is None or expected != tuple(getattr(current, key) for key in fields):
        session.rollback()
        return None
    from services.monitoring.identity_guard import identity_problem, block_identity
    reason = identity_problem(session, current)
    if reason:
        block_identity(session, current, reason)
    previous = session.scalar(select(CheckResult.checked_at).where(
        CheckResult.device_id == current.id, CheckResult.identity_revision == current.identity_revision,
        CheckResult.target_host == current.host)
                              .order_by(CheckResult.checked_at.desc()).limit(1))
    if (current.identity_blocked or (started_at is not None and (not current.enabled or not current.authorized)) or
        (scheduled_at is not None and utc_timestamp(current.next_check_at) != utc_timestamp(lease_until)) or
        (current.identity_changed_at and utc_timestamp(checked) < utc_timestamp(current.identity_changed_at)) or
        (previous and utc_timestamp(previous) > utc_timestamp(checked))):
        session.commit()
        return None
    check = CheckResult(device_id=device.id, checked_at=checked, ok=result.ok,
                        latency_ms=result.latency_ms, http_status=result.http_status,
                        cert_expires_at=result.cert_expires_at, error_code=result.error_code, detail=result.detail,
                        target_host=current.host, identity_revision=current.identity_revision)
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
            "interval_seconds", "timeout_seconds", "enabled", "authorized", "status", "next_check_at", "created_at",
            "identity_revision", "identity_blocked", "identity_changed_at")}


def serialize_check(check):
    return {key: utc_timestamp(getattr(check, key)) for key in ("id", "device_id", "checked_at", "ok", "latency_ms", "http_status",
            "cert_expires_at", "error_code", "detail", "target_host", "identity_revision")}
