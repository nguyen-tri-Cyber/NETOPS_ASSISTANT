"""Separate private administrator MCP endpoint with its own file-backed capability."""
import os
from pathlib import Path
import secrets

from starlette.responses import JSONResponse
from services.monitoring.admin_mcp import create_admin_server


def create_app(server=None):
    header = Path(os.environ['CHATGPT_MCP_TOKEN_FILE']).read_text(encoding='utf-8').strip()
    token = header.removeprefix('Bearer ')
    if len(token) < 32 or any(char.isspace() for char in token):
        raise RuntimeError('A dedicated administrator MCP token of at least 32 characters is required')
    required = 'Bearer ' + token
    server = server or create_admin_server()
    inner = server.streamable_http_app(stateless_http=True, json_response=True, host='chatgpt-mcp')

    async def app(scope, receive, send):
        if scope['type'] == 'http':
            auth = next((v.decode('latin-1') for k,v in scope.get('headers',[]) if k.lower()==b'authorization'),'')
            if not secrets.compare_digest(auth, required):
                await JSONResponse({'detail':'Unauthorized'},status_code=401)(scope,receive,send)
                return
        await inner(scope,receive,send)
    return app
