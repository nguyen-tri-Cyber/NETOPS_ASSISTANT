"""Real MCP Streamable HTTP app plus liveness endpoint; no fixture route."""
from starlette.responses import JSONResponse
from starlette.routing import Route

from services.mcp_tools.server import create_mcp_server
from shared.contracts import VERSION

mcp = create_mcp_server()
app = mcp.streamable_http_app(stateless_http=True, json_response=True)


async def health(request):
    return JSONResponse({"status": "ok", "service": "mcp_tools", "mode": "real",
                         "contract_version": VERSION})


app.routes.append(Route("/health", health))
