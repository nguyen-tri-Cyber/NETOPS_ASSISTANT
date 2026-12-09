"""Incident state transitions driven only by persisted measured checks."""
import os
from sqlalchemy import or_, select, update
from services.monitoring.models import CheckResult, Incident, Notification, AuditLog, utcnow, utc_timestamp
from services.monitoring.operations import telegram_settings

FAILURES_TO_OPEN = 3
SUCCESSES_TO_RECOVER = 2


def current_identity_checks(device):
    """Select measurements whose target and revision match the current identity."""
    query = select(CheckResult).where(
        CheckResult.device_id == device.id, CheckResult.identity_revision == device.identity_revision,
        CheckResult.target_host == device.host)
    if device.identity_changed_at:
        query = query.where(CheckResult.checked_at >= device.identity_changed_at)
    return query


def supersede_availability_incidents(session, device):
    outdated = session.scalars(select(Incident).where(
        Incident.device_id == device.id, Incident.source == 'availability', Incident.is_open,
        or_(Incident.identity_revision != device.identity_revision, Incident.identity_revision.is_(None)),
    ).with_for_update()).all()
    for incident in outdated:
        incident.superseded_at = device.identity_changed_at or utcnow()
        session.execute(update(Notification).where(
            Notification.incident_id == incident.id, Notification.status.in_(('pending', 'failed')),
        ).values(status='cancelled', next_attempt_at=None))
        session.add(AuditLog(actor='monitor', action='incident.superseded', object_type='incident',
                             object_id=incident.id, detail={'device_id': device.id,
                             'identity_revision': device.identity_revision}))


def _queue_notification(session, incident: Incident, event: str):
    settings = telegram_settings(session)
    if os.environ.get("TELEGRAM_BOT_TOKEN") and settings['enabled'] and settings['chat_ids']:
        session.add(Notification(incident_id=incident.id, event=event, channel="telegram", status="pending"))


def process_check(session, device, check: CheckResult):
    """Called in the same transaction as saving a check."""
    session.flush()
    open_incident = session.scalar(select(Incident).where(
        Incident.device_id == device.id, Incident.source == 'availability', Incident.is_open).with_for_update())
    if open_incident and open_incident.identity_revision != device.identity_revision:
        supersede_availability_incidents(session, device)
        open_incident = None
    if open_incident:
        if check.ok:
            open_incident.recovery_count += 1
            if open_incident.recovery_count >= SUCCESSES_TO_RECOVER:
                open_incident.recovered_at = check.checked_at
                session.flush()
                _queue_notification(session, open_incident, "recovered")
                session.add(AuditLog(actor="monitor", action="incident.recovered", object_type="incident",
                                     object_id=open_incident.id, detail={"device_id": device.id, "check_id": check.id}))
        else:
            open_incident.failure_count += 1
            open_incident.recovery_count = 0
        return open_incident
    if check.ok:
        return None
    recent = session.scalars(current_identity_checks(device)
                             .order_by(CheckResult.id.desc()).limit(FAILURES_TO_OPEN)).all()
    if len(recent) < FAILURES_TO_OPEN or any(r.ok for r in recent):
        return None
    incident = Incident(device_id=device.id, identity_revision=check.identity_revision, opened_at=check.checked_at,
                        severity="critical" if device.service_type in ("https", "tls") else "warning",
                        failure_count=FAILURES_TO_OPEN, summary=f"{device.name}: {check.error_code or 'check failed'}")
    session.add(incident)
    session.flush()
    _queue_notification(session, incident, "opened")
    session.add(AuditLog(actor="monitor", action="incident.opened", object_type="incident",
                         object_id=incident.id, detail={"device_id": device.id, "check_id": check.id}))
    return incident


def serialize_incident(x):
    return {key: utc_timestamp(getattr(x, key)) for key in ("id", "device_id", "source", "opened_at", "recovered_at",
            "superseded_at", "identity_revision", "acknowledged_at", "acknowledged_by", "severity", "failure_count",
            "recovery_count", "summary")}
