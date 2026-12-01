"""Minimal, redacted evidence for AI and read-only MCP tools."""
from sqlalchemy import select
from services.monitoring.models import Device, CheckResult, Metric, Incident


def device_evidence(session, device_id: int):
    device = session.get(Device, device_id)
    if device is None or not device.authorized or not device.enabled:
        raise ValueError("Device is not authorized or does not exist")
    checks = session.scalars(select(CheckResult).where(CheckResult.device_id == device_id)
                             .order_by(CheckResult.id.desc()).limit(10)).all()
    incidents = session.scalars(select(Incident).where(Incident.device_id == device_id)
                                .order_by(Incident.id.desc()).limit(5)).all()
    # Only controlled, bounded fields; host/IP, raw HTTP body, credentials and logs are excluded.
    return {
        "device_id": device.id,
        "alias": f"device-{device.id}",
        "service_type": device.service_type,
        "measured_status": device.status,
        "checks": [{"at": c.checked_at.isoformat(), "ok": c.ok, "latency_ms": c.latency_ms,
                    "http_status": c.http_status, "error_code": c.error_code,
                    "cert_expires_at": c.cert_expires_at.isoformat() if c.cert_expires_at else None}
                   for c in checks],
        "incidents": [{"id": i.id, "severity": i.severity, "opened_at": i.opened_at.isoformat(),
                       "recovered_at": i.recovered_at.isoformat() if i.recovered_at else None}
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
