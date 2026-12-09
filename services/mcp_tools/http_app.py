"""Real MCP Streamable HTTP app plus liveness endpoint; no fixture route."""
import os
from secrets import compare_digest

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
    inner = mcp.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)
else:
    inner = mcp.streamable_http_app(stateless_http=True, json_response=True, host=cfg.host)


async def health(request):
    return JSONResponse({"status": "ok", "service": "mcp_tools", "mode": "real",
                         "contract_version": VERSION})


inner.routes.append(Route("/health", health))


async def app(scope, receive, send):
    if scope["type"] == "http" and scope["path"] != "/health":
        token = os.getenv("NETOPS_TOOLS_TOKEN", "")
        authorization = next((value for key, value in scope["headers"] if key == b"authorization"), b"")
        if not token or not compare_digest(authorization, f"Bearer {token}".encode()):
            response = JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                    headers={"WWW-Authenticate": "Bearer"})
            await response(scope, receive, send)
            return
    await inner(scope, receive, send)
