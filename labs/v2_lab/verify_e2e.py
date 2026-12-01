"""Reproducible, destructive-only-to-labtest Docker E2E verification.

Run after bringing up the isolated stack with project netops-v2-labtest.
Credentials are read from an ignored env file and never printed.
"""
import json
import os
import subprocess
import time
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env.v2.local"
COMPOSE = ["docker", "compose", "--env-file", str(ENV_FILE), "-p", "netops-v2-labtest",
           "-f", str(ROOT / "compose.monitoring.yaml"), "-f", str(ROOT / "compose.lab.yaml")]


def docker(*args):
    return subprocess.run([*COMPOSE, *args], cwd=ROOT, capture_output=True, text=True, check=True)


def main():
    if not ENV_FILE.is_file():
        raise SystemExit("Create ignored .env.v2.local before running the lab")
    config = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line)
    base = "http://127.0.0.1:" + config.get("MONITOR_HOST_PORT", "8010")
    admin = {"Authorization": "Bearer " + config["MONITOR_ADMIN_TOKEN"]}
    operator = {"Authorization": "Bearer " + config["MONITOR_OPERATOR_TOKEN"]}
    viewer = {"Authorization": "Bearer " + config["MONITOR_VIEWER_TOKEN"]}
    results = {}
    with httpx.Client(base_url=base, timeout=8) as api:
        assert api.get("/health").json()["mode"] == "lab"
        assert api.get("/api/v2/devices").status_code == 401

        def create(name, host, kind, port, path="/"):
            data = {"name": name, "host": host, "service_type": kind, "port": port,
                    "path": path, "authorized": True, "interval_seconds": 300}
            existing = next((x for x in api.get("/api/v2/devices", headers=admin).json()
                             if x["name"] == name), None)
            if existing:
                return existing["id"], data
            response = api.post("/api/v2/devices", headers=admin, json=data)
            assert response.status_code == 201, (name, response.status_code, response.text[:200])
            return response.json()["id"], data

        web, web_data = create("e2e-web", "lab-web", "http", 8080)
        dns, _ = create("e2e-dns", "lab-dns", "dns", 5353, "/lab.test")
        tls, _ = create("e2e-tls", "lab-tls", "tls", 8443)
        host, _ = create("e2e-host", "lab-host", "tcp", 8081)
        db, _ = create("e2e-db", "lab-db", "tcp", 5432)
        outside, _ = create("e2e-outside", "8.8.8.8", "tcp", 53)

        assert api.get("/api/v2/devices", headers=viewer).status_code == 200
        assert api.post("/api/v2/devices", headers=viewer, json=web_data).status_code == 403
        assert api.post(f"/api/v2/devices/{web}/check", headers=viewer).status_code == 403
        assert api.post("/api/v2/devices", headers=operator, json=web_data).status_code == 403
        assert api.get("/api/v2/audit", headers=operator).status_code == 403
        assert api.post(f"/api/v2/devices/{web}/check", headers=operator).status_code == 200
        results["rbac"] = "viewer read only; operator check only; admin CRUD/audit"

        def check(device_id):
            response = api.post(f"/api/v2/devices/{device_id}/check", headers=operator)
            assert response.status_code == 200, (device_id, response.status_code, response.text[:200])
            return response.json()

        assert api.post(f"/api/v2/devices/{outside}/check", headers=operator).status_code == 403
        assert api.get(f"/api/v2/devices/{outside}/checks", headers=viewer).json() == []
        results["allowlist"] = "external target rejected with 403 and no persisted check"
        for device_id in (dns, tls, host, db):
            assert check(device_id)["ok"] is True, device_id
        results["baseline"] = "DNS/TLS/TCP host/PostgreSQL probes succeeded"

        try:
            docker("exec", "-T", "lab-web", "python", "-m", "labs.v2_lab.control", "web", "503")
            failures = [check(web) for _ in range(3)]
            assert all(not x["ok"] and x["http_status"] == 503 for x in failures)
            incidents = api.get("/api/v2/incidents?open_only=true", headers=viewer).json()
            assert len([x for x in incidents if x["device_id"] == web]) == 1
            results["http_503"] = "three measured HTTP 503 checks opened one incident"
        finally:
            docker("exec", "-T", "lab-web", "python", "-m", "labs.v2_lab.control", "web", "ok")
        assert all(check(web)["ok"] for _ in range(2))
        web_incident = next(x for x in api.get("/api/v2/incidents", headers=viewer).json() if x["device_id"] == web)
        assert web_incident["recovered_at"] is not None
        results["http_recovery"] = "two successful checks recovered incident"

        try:
            docker("exec", "-T", "lab-dns", "python", "-m", "labs.v2_lab.control", "dns", "nxdomain")
            failed = check(dns)
            assert not failed["ok"] and failed["error_code"] == "DNS_RCODE_3", failed
        finally:
            docker("exec", "-T", "lab-dns", "python", "-m", "labs.v2_lab.control", "dns", "ok")
        assert check(dns)["ok"]
        results["dns"] = "NXDOMAIN measured, then successful recovery"

        try:
            docker("exec", "-T", "lab-tls", "python", "-m", "labs.v2_lab.control", "tls", "expired")
            failed = check(tls)
            assert not failed["ok"] and failed["error_code"] == "TLS_CERT_INVALID", failed
        finally:
            docker("exec", "-T", "lab-tls", "python", "-m", "labs.v2_lab.control", "tls", "ok")
        assert check(tls)["ok"]
        results["tls"] = "expired certificate rejected, valid certificate accepted after recovery"

        try:
            docker("exec", "-T", "-u", "root", "lab-host", "python", "-m", "labs.v2_lab.control", "loss", "50")
            samples = [check(host)["ok"] for _ in range(20)]
            assert any(samples) and not all(samples), samples
            results["packet_loss"] = {"success": sum(samples), "failed": len(samples) - sum(samples)}
        finally:
            docker("exec", "-T", "-u", "root", "lab-host", "python", "-m", "labs.v2_lab.control", "loss", "ok")
        assert check(host)["ok"]

        docker("stop", "lab-web")
        try:
            assert not check(web)["ok"]
        finally:
            docker("start", "lab-web")
        time.sleep(1)
        assert check(web)["ok"]
        results["service_stop"] = "container stop caused failed check; start restored service"

        llm_container = "netops-v2-labtest-llm-1"
        running = subprocess.run(["docker", "inspect", "--format", "{{.State.Running}}", llm_container],
                                 capture_output=True, text=True)
        llm_was_running = running.returncode == 0 and running.stdout.strip() == "true"
        if llm_was_running:
            subprocess.run(["docker", "stop", llm_container], capture_output=True, check=True)
        try:
            autonomous_data = {"name": "e2e-autonomous", "host": "lab-db", "service_type": "tcp", "port": 5432,
                               "authorized": True, "interval_seconds": 5}
            old = next((x for x in api.get("/api/v2/devices", headers=admin).json()
                        if x["name"] == "e2e-autonomous"), None)
            if old:
                autonomous = old["id"]
                before = len(api.get(f"/api/v2/devices/{autonomous}/checks", headers=viewer).json())
            else:
                autonomous = api.post("/api/v2/devices", headers=admin, json=autonomous_data).json()["id"]
                before = 0
            time.sleep(8)
            after = len(api.get(f"/api/v2/devices/{autonomous}/checks", headers=viewer).json())
            assert after > before, (before, after)
            response = api.post(f"/api/v2/devices/{web}/diagnose", headers=operator)
            assert response.status_code == 200 and "LLM_UNAVAILABLE" in response.text
        finally:
            if llm_was_running:
                subprocess.run(["docker", "start", llm_container], capture_output=True, check=True)
        results["llm_down"] = {"worker_checks_before": before, "worker_checks_after": after,
                               "diagnose": "LLM_UNAVAILABLE"}

        assert api.get(f"/api/v2/devices/{web}/metrics", headers=viewer).status_code == 200
        assert api.get("/api/v2/audit", headers=admin).status_code == 200
        results["persistence"] = "checks, metrics, incidents and audit read from PostgreSQL"
        docker("restart", "monitor-api")
        for _ in range(20):
            try:
                if api.get("/health").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        assert api.get(f"/api/v2/devices/{web}/checks", headers=viewer).json()
        results["restart"] = "checks remained readable after API container restart"
        statuses = [api.get("/api/v2/devices", headers=viewer).status_code for _ in range(121)]
        assert 429 in statuses
        results["rate_limit"] = "viewer received HTTP 429 within 121 requests"
    print(json.dumps(results, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
