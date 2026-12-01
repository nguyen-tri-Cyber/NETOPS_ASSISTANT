"""Inspect the exact lab-only evidence eligible for external Gemini diagnosis."""
from pathlib import Path
import json

import httpx

ROOT = Path(__file__).resolve().parents[2]
config = dict(line.split("=", 1) for line in (ROOT / ".env.v2.local").read_text().splitlines() if "=" in line)
headers = {"Authorization": "Bearer " + config["MONITOR_OPERATOR_TOKEN"]}
with httpx.Client(base_url="http://127.0.0.1:" + config.get("MONITOR_HOST_PORT", "8010")) as api:
    devices = api.get("/api/v2/devices", headers=headers).json()
    device_id = next(x["id"] for x in devices if x["name"] == "e2e-web" and x["host"] == "lab-web")
    payload = api.get(f"/api/v2/devices/{device_id}/evidence", headers=headers).json()
    assert set(payload) == {"evidence", "assessment"}
    assert set(payload["evidence"]) == {"device_id", "alias", "service_type", "measured_status", "checks", "incidents"}
    assert all(set(x) == {"at", "ok", "latency_ms", "http_status", "error_code", "cert_expires_at"}
               for x in payload["evidence"]["checks"])
    assert all(set(x) == {"id", "severity", "opened_at", "recovered_at"}
               for x in payload["evidence"]["incidents"])
    serialized = json.dumps(payload, ensure_ascii=False)
    assert not any(s in serialized for s in ("lab-web", "127.0.0.1", "Bearer ", "GEMINI_API_KEY", "MONITOR_"))
    print(json.dumps({"device": "e2e-web isolated lab", "field_names": list(payload["evidence"]),
                      "checks": len(payload["evidence"]["checks"]),
                      "incidents": len(payload["evidence"]["incidents"]),
                      "contains_host_or_secret": False}))
