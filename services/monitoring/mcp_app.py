"""Private MCP endpoint with an explicit bearer token gate."""
import os
import secrets
from starlette.responses import JSONResponse
from starlette.routing import Route
from services.monitoring.mcp_server import create_server

server = create_server()
inner = server.streamable_http_app(stateless_http=True, json_response=True, host="monitor-mcp")


async def app(scope, receive, send):
    if scope["type"] == "http":
        required = os.environ.get("MONITOR_MCP_TOKEN", "")
        auth = next((v.decode("latin-1") for k, v in scope.get("headers", []) if k.lower() == b"authorization"), "")
        if not required or not secrets.compare_digest(auth, f"Bearer {required}"):
            await JSONResponse({"detail": "Unauthorized"}, status_code=401)(scope, receive, send)
            return
    await inner(scope, receive, send)
