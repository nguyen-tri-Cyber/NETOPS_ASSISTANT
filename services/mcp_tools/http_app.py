"""Real MCP Streamable HTTP app plus liveness endpoint; no fixture route."""
import os

from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import Route

from services.mcp_tools.config import Settings
from services.mcp_tools.server import create_mcp_server
from shared.contracts import VERSION

cfg = Settings.from_env()
mcp = create_mcp_server(cfg)

raw_hosts = os.getenv("MCP_ALLOWED_HOSTS", "").strip()
if raw_hosts:
    allowed_hosts = [h.strip() for h in raw_hosts.split(",") if h.strip()]
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[f"http://{h}" for h in allowed_hosts],
    )
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)
else:
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, host=cfg.host)


async def health(request):
    return JSONResponse({"status": "ok", "service": "mcp_tools", "mode": "real",
                         "contract_version": VERSION})


app.routes.append(Route("/health", health))
