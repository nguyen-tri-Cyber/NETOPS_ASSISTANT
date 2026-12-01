"""Isolated browser-test server. Never point PORTAL_TEST_DATABASE_URL at an existing DB.

Run: python -m tests.portal_browser_server (or uvicorn tests.portal_browser_server:app).
All device/check/incident rows are created through the real API by browser tests.
"""
import os
from fastapi import Response
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from services.monitoring.db import Base
from services.monitoring.main import create_app

url = os.getenv("PORTAL_TEST_DATABASE_URL", "sqlite://")
if url != "sqlite://" and not url.endswith("/portal_ui_test"):
    raise RuntimeError("Browser tests require a dedicated portal_ui_test database")
for role in ("admin", "operator", "viewer"):
    os.environ[f"MONITOR_{role.upper()}_TOKEN"] = f"portal-browser-test-{role}"
os.environ["MONITOR_RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["MONITOR_MODE"] = "production"
os.environ["ALLOWED_NETWORKS"] = "127.0.0.1/32,::1/128"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:19999"
os.environ['NETOPS_ADMIN_USERNAME']='admin'
os.environ['NETOPS_ADMIN_PASSWORD']='portal-browser-password'
engine = create_engine(url, **({"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
                              if url == "sqlite://" else {}))
Base.metadata.create_all(engine)
app = create_app(engine)


@app.head("/probe-target")
def target():
    return Response(status_code=200)
