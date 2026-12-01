"""Exercise live V2 diagnosis without printing prompts, secrets or model output."""
import json
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[2]
config = dict(line.split("=", 1) for line in (ROOT / ".env.v2.local").read_text().splitlines() if "=" in line)
base = "http://127.0.0.1:" + config.get("MONITOR_HOST_PORT", "8010")
headers = {"Authorization": "Bearer " + config["MONITOR_OPERATOR_TOKEN"]}
with httpx.Client(base_url=base, timeout=90) as api:
    devices = api.get("/api/v2/devices", headers=headers).json()
    device_id = next(device["id"] for device in devices if device["name"] == "e2e-web")
    with api.stream("POST", f"/api/v2/devices/{device_id}/diagnose", headers=headers) as response:
        response.raise_for_status()
        events = []
        data_lines = 0
        error_codes = []
        for line in response.iter_lines():
            if line.startswith("event: "):
                events.append(line[7:])
            elif line.startswith("data: "):
                data_lines += 1
                if '"code"' in line:
                    try:
                        error_codes.append(json.loads(line[6:]).get("code"))
                    except json.JSONDecodeError:
                        pass
        print(json.dumps({"events": events, "data_lines": data_lines, "error_codes": error_codes}))
        if error_codes or "done" not in events:
            raise SystemExit(1)
