"""Boot the tested image on a disposable Compose project and PostgreSQL volume."""

import argparse
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SERVICES = (
    "monitor-db", "llm", "tools", "agent", "monitor-api",
    "monitor-worker", "monitor-notify", "monitor-mcp", "chatgpt-mcp",
)
PROBE = """
import os
import httpx

with httpx.Client(base_url="http://127.0.0.1:8010", timeout=5, trust_env=False) as client:
    response = client.get("/health")
    response.raise_for_status()
    assert response.json() == {"status": "ok", "service": "monitoring", "mode": "production"}
    assert client.get("/api/v2/devices").status_code == 401
    response = client.get(
        "/api/v2/devices",
        headers={"Authorization": "Bearer " + os.environ["MONITOR_ADMIN_TOKEN"]},
    )
    response.raise_for_status()
    assert response.json() == []
    response = client.get("/")
    response.raise_for_status()
    assert response.headers["content-type"].startswith("text/html")
"""


def smoke(image):
    project = f"netops-ci-{secrets.token_hex(6)}"
    base = ROOT / "compose.yaml"
    variables = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", base.read_text(encoding="utf-8")))
    env = {key: value for key, value in os.environ.items() if key.upper() not in variables}
    config = {
        "NETOPS_IMAGE": image,
        "MONITOR_DB_PASSWORD": secrets.token_hex(24),
        "NETOPS_INTERNAL_TOKEN": secrets.token_hex(32),
        "NETOPS_TOOLS_TOKEN": secrets.token_hex(32),
        "MONITOR_MCP_TOKEN": secrets.token_hex(32),
        "MONITOR_ADMIN_TOKEN": secrets.token_hex(32),
        "NETOPS_ADMIN_USERNAME": "ci-admin",
        "NETOPS_ADMIN_PASSWORD": secrets.token_hex(24),
        "NETOPS_TUNNEL_ID": "ci-unused",
        "LLM_MODE": "gemini",
    }
    with TemporaryDirectory(prefix="netops-ci-") as temporary:
        path = Path(temporary)
        shutil.copyfile(base, path / "compose.yaml")
        (path / ".env").write_text(
            "".join(f"{key}={value}\n" for key, value in config.items()), encoding="utf-8"
        )
        secrets_dir = path / "data" / "chatgpt-tunnel"
        secrets_dir.mkdir(parents=True)
        for directory in ("data/device-logs", "data/snmp-secrets", "logs"):
            (path / directory).mkdir()
        authorization = secrets_dir / "mcp-authorization.key"
        authorization.write_text(f"Bearer {secrets.token_hex(32)}\n", encoding="utf-8")
        authorization.chmod(0o644)  # The image runs as a non-root UID.
        (path / "ci.yaml").write_text(
            f"""
services:
  monitor-api:
    ports: !reset []
volumes:
  monitor_pgdata:
    name: {project}-pgdata
networks:
  monitor-internal:
    ipam: !reset null
""",
            encoding="utf-8",
        )
        command = [
            "docker", "compose", "-p", project, "--env-file", ".env",
            "-f", "compose.yaml", "-f", "ci.yaml",
        ]

        def compose(*args, check=True):
            subprocess.run([*command, *args], cwd=path, env=env, check=check, timeout=240)

        compose("config", "--quiet")
        try:
            compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "150", *SERVICES)
            compose("exec", "-T", "monitor-api", "alembic", "current", "--check-heads")
            compose("exec", "-T", "monitor-api", "python", "-c", PROBE)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            compose("ps", "--all", check=False)
            compose("logs", "--no-color", "--tail", "50", *SERVICES, check=False)
            raise
        finally:
            compose("down", "--volumes", "--remove-orphans", "--timeout", "10")
    print("Compose, PostgreSQL migrations, and portal API smoke checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Locally built image to test")
    smoke(parser.parse_args().image)
