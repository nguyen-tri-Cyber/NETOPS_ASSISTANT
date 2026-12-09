"""Minimal, redacted evidence for AI and read-only MCP tools."""
from sqlalchemy import select
from services.monitoring.models import Device, CheckResult, Metric, Incident
from services.monitoring.incidents import current_identity_checks
from shared.timestamps import utc_iso
from shared.measurement_semantics import measurement_for
from services.monitoring.snmp_service import snmp_evidence


def device_evidence(session, device_id: int):
    device = session.get(Device, device_id)
    if device is None or not device.authorized or not device.enabled:
        raise ValueError("Device is not authorized or does not exist")
    checks = [] if device.identity_blocked else session.scalars(
        current_identity_checks(device).order_by(CheckResult.id.desc()).limit(10)).all()
    incident_query = select(Incident).where(Incident.device_id == device_id, Incident.superseded_at.is_(None),
        (Incident.source != 'availability') | (Incident.identity_revision == device.identity_revision))
    if device.identity_changed_at:
        incident_query = incident_query.where(Incident.opened_at >= device.identity_changed_at)
    incidents = [] if device.identity_blocked else session.scalars(
        incident_query.order_by(Incident.id.desc()).limit(5)).all()
    packet_stats = {}
    if device.service_type == 'icmp' and checks:
        rows = session.scalars(select(Metric).where(Metric.device_id == device_id,
            Metric.measured_at.in_([c.checked_at for c in checks]),
            Metric.name.in_(['icmp_packets_sent','icmp_echo_replies','icmp_no_reply_percent','icmp_sample_complete']))).all()
        for row in rows:
            field = row.name if row.name == 'icmp_no_reply_percent' else row.name.removeprefix('icmp_')
            value = bool(row.value) if field == 'sample_complete' else float(row.value) if field == 'icmp_no_reply_percent' else int(row.value)
            packet_stats.setdefault(utc_iso(row.measured_at), {})[field] = value
    # Only controlled, bounded fields; host/IP, raw HTTP body, credentials and logs are excluded.
    return {
        "device_id": device.id,
        "identity_revision": device.identity_revision,
        "alias": f"device-{device.id}",
        "service_type": device.service_type,
        "target_category": device.target_category,
        "target_kind": device.target_kind,
        "measured_status": device.status if checks else "unknown",
        "measurement": measurement_for(device.service_type),
        "snmp": snmp_evidence(session, device_id, 2),
        "sample": {"returned_checks":len(checks), "limit":10,
                   "successful_checks":sum(c.ok for c in checks),
                   "timeout_checks":sum(c.error_code == 'TIMEOUT' for c in checks),
                   "first_at":utc_iso(min(c.checked_at for c in checks)) if checks else None,
                   "last_at":utc_iso(max(c.checked_at for c in checks)) if checks else None,
                   "scope":"latest saved checks for the current identity revision"},
        "checks": [{"id": c.id, "at": utc_iso(c.checked_at), "ok": c.ok, "latency_ms": c.latency_ms,
                    "http_status": c.http_status, "error_code": c.error_code,
                    **packet_stats.get(utc_iso(c.checked_at), {}),
                    "cert_expires_at": utc_iso(c.cert_expires_at)}
                   for c in checks],
        "incidents": [{"id": i.id, "severity": i.severity, "opened_at": utc_iso(i.opened_at),
                       "recovered_at": utc_iso(i.recovered_at)}
                      for i in incidents],
    }


def classify_evidence(evidence):
    checks = evidence["checks"]
    if not checks:
        return {"confirmed": [], "hypotheses": [], "missing": ["No measured check results yet"]}
    newest = checks[0]
    confirmed = [f"Latest measured check at {newest['at']}: {'success' if newest['ok'] else 'failure'}"]
    if newest["http_status"] is not None:
        confirmed.append(f"HTTP status {newest['http_status']}")
    if newest["error_code"]:
        confirmed.append(f"Observed error code {newest['error_code']}")
    return {"confirmed": confirmed, "hypotheses": [],
            "missing": ["Root cause is not established by availability checks alone"]}
