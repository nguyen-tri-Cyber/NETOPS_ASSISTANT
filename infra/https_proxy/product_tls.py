"""Product TLS edge: preserve sessions, CSRF origin, upstream status and SSE chunks."""
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask


def create_proxy_app(upstream, transport=None):
    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(transport=transport, trust_env=False,
                                     timeout=httpx.Timeout(180, connect=3)) as client:
            app.state.client = client
            yield

    app = FastAPI(lifespan=lifespan)

    @app.api_route('/{path:path}', methods=['GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'])
    async def forward(path: str, request: Request):
        # Forward a fixed allowlist; never accept client-supplied proxy identity.
        headers = {k: v for k, v in request.headers.items() if k in {
            'authorization', 'content-type', 'accept', 'cookie', 'x-csrf-token', 'origin', 'host',
            'if-none-match', 'if-modified-since'}}
        headers['x-forwarded-proto'] = 'https'
        headers['x-forwarded-for'] = request.client.host if request.client else 'unknown'
        url = upstream.rstrip('/') + '/' + path
        if request.url.query:
            url += '?' + request.url.query
        client = request.app.state.client
        try:
            response = await client.send(client.build_request(request.method, url,
                headers=headers, content=await request.body()), stream=True)
        except httpx.HTTPError:
            return JSONResponse({'detail': 'Không kết nối được dịch vụ sản phẩm.'}, status_code=503)

        async def chunks():
            try:
                # Mock transports may already have consumed a fixed response.
                if response.is_stream_consumed:
                    yield response.content
                else:
                    async for chunk in response.aiter_raw():
                        yield chunk
            finally:
                await response.aclose()

        result = StreamingResponse(chunks(), status_code=response.status_code,
                                   background=BackgroundTask(response.aclose))
        excluded = {b'connection', b'transfer-encoding', b'content-length', b'keep-alive', b'proxy-authenticate',
                    b'proxy-authorization', b'te', b'trailer', b'upgrade', b'x-accel-buffering'}
        result.raw_headers = [(k, v) for k, v in response.headers.raw if k.lower() not in excluded]
        result.raw_headers.append((b'x-accel-buffering', b'no'))
        result.raw_headers.append((b'strict-transport-security', b'max-age=31536000'))
        return result

    return app


app = create_proxy_app(os.getenv('NETOPS_TLS_UPSTREAM', 'http://monitor-api:8010'))
