"""Read-only MCP SDK server over private Streamable HTTP."""
import json
from typing import Annotated
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent
from pydantic import Field
from sqlalchemy import select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.evidence import device_evidence
from services.monitoring.models import Device, Metric, Incident, CheckResult
from shared.timestamps import utc_iso
from shared.measurement_semantics import MEASUREMENT_INSTRUCTIONS
from services.monitoring.snmp_service import snmp_evidence


def create_server(sessions=None):
    sessions = sessions or make_session_factory(make_engine())
    server = MCPServer(name="netops-monitor-readonly", instructions="Read monitoring evidence for authorized devices, or saved discovery inventory including unconfirmed assets. Discovery is not monitoring authorization. Never scan or enroll through these tools. " + MEASUREMENT_INSTRUCTIONS)

    def payload(data):
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(data, ensure_ascii=False))],
                              structured_content=data, is_error=False)

    def authorized_evidence(session, device_id):
        try:
            return device_evidence(session, device_id)
        except ValueError:
            raise ToolError("Device is not authorized or does not exist") from None

    @server.tool()
    def list_devices() -> CallToolResult:
        """List aliases and measured statuses of authorized monitored devices."""
        with sessions() as session:
            devices = session.scalars(select(Device).where(Device.authorized.is_(True), Device.enabled.is_(True))
                                      .order_by(Device.id).limit(100)).all()
            return payload({"devices": [{"id": d.id, "alias": f"device-{d.id}", "service_type": d.service_type,
                                         "target_category": d.target_category, "target_kind": d.target_kind,
                                         "measured_status": d.status} for d in devices]})

    @server.tool()
    def get_metrics(device_id: Annotated[int, Field(strict=True, ge=1)],
                    limit: Annotated[int, Field(strict=True, ge=1, le=100)] = 20) -> CallToolResult:
        """Read measured latency history for an authorized device ID."""
        with sessions() as session:
            evidence = authorized_evidence(session, device_id)
            rows = session.scalars(select(Metric).where(Metric.device_id == device_id)
                                   .order_by(Metric.id.desc()).limit(limit)).all()
            return payload({"device_id": device_id, "measurement":evidence['measurement'],
                         "measurement_interpretation":MEASUREMENT_INSTRUCTIONS, "returned_metrics":len(rows),
                         "metrics": [{"at": utc_iso(x.measured_at), "name": x.name,
                         "value": x.value, "unit": x.unit} for x in rows]})

    @server.tool()
    def get_incident_history(device_id: Annotated[int, Field(strict=True, ge=1)]) -> CallToolResult:
        """Read recent incident history for an authorized device ID."""
        with sessions() as session:
            return payload({"device_id": device_id, "incidents": authorized_evidence(session, device_id)["incidents"]})

    @server.tool()
    def get_http_status(device_id: Annotated[int, Field(strict=True, ge=1)]) -> CallToolResult:
        """Read the latest measured HTTP status, without making a new request."""
        with sessions() as session:
            evidence = authorized_evidence(session, device_id)
            if evidence["service_type"] not in ("http", "https"):
                raise ValueError("Device is not an HTTP service")
            latest = evidence["checks"][0] if evidence["checks"] else None
            return payload({"device_id": device_id, "observed": latest})

    @server.tool()
    def get_tls_certificate(device_id: Annotated[int, Field(strict=True, ge=1)]) -> CallToolResult:
        """Read latest measured certificate expiry/verification result."""
        with sessions() as session:
            evidence = authorized_evidence(session, device_id)
            if evidence["service_type"] not in ("tls", "https"):
                raise ValueError("Device is not a TLS service")
            latest = evidence["checks"][0] if evidence["checks"] else None
            return payload({"device_id": device_id, "observed": latest})

    @server.tool()
    def get_snmp(device_id: Annotated[int, Field(strict=True, ge=1)],
                 limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 2,
                 before_id: Annotated[int, Field(strict=True, ge=1)] | None = None) -> CallToolResult:
        """Read saved SNMP interface status, bandwidth/errors and MAC history. No probing or SET.
        Missing values are unknown; observed failures do not establish their root cause.
        """
        with sessions() as session:
            authorized_evidence(session, device_id)
            return payload(snmp_evidence(session, device_id, limit, before_id))

    @server.tool()
    def get_discovery(limit: Annotated[int, Field(strict=True,ge=1,le=50)] = 20,
                      before_id: Annotated[int, Field(strict=True,ge=1)] | None = None,
                      scope_id: Annotated[int, Field(strict=True,ge=1)] | None = None,
                      asset_id: Annotated[int, Field(strict=True,ge=1)] | None = None) -> CallToolResult:
        """Read saved discovery inventory (including unconfirmed assets) and IP history. No scan or authorization writes."""
        from services.monitoring.discovery_ai import discovery_evidence
        with sessions() as session:
            return payload(discovery_evidence(session,limit,before_id,scope_id,asset_id))

    return server
