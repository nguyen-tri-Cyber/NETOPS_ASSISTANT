"""Shared portal delivery and fixed-upstream adapters; monitoring remains authoritative."""
import os
from pathlib import Path

import httpx
from fastapi import Request
from fastapi import HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

FRONTEND_DIR = Path(__file__).parent
PORTAL_DIR = FRONTEND_DIR / "portal"
ROOT = FRONTEND_DIR.parents[1]


def portal_html():
    return (PORTAL_DIR / "index.html").read_text(encoding="utf-8")


def upstream_client():
    return httpx.AsyncClient(timeout=httpx.Timeout(90, connect=3), trust_env=False, follow_redirects=False)


async def proxy_request(request: Request, upstream: str, *, browser_session=False):
    """Fixed upstream; V2 alone forwards its session after same-origin validation."""
    client = upstream_client()
    headers = {key: request.headers[key] for key in ("authorization", "content-type") if key in request.headers}
    if browser_session:
        origin = request.headers.get('origin')
        if request.method not in ('GET','HEAD','OPTIONS') and origin and origin.rstrip('/') != str(request.base_url).rstrip('/'):
            await client.aclose()
            return JSONResponse({'detail':'Nguồn yêu cầu không hợp lệ.'},status_code=403)
        for key in ('cookie','x-csrf-token'):
            if key in request.headers:
                headers[key] = request.headers[key]
    url = upstream.rstrip("/") + request.url.path
    if request.url.query:
        url += "?" + request.url.query
    try:
        outgoing = client.build_request(request.method, url, headers=headers, content=await request.body())
        response = await client.send(outgoing, stream=True)
    except httpx.HTTPError:
        await client.aclose()
        return JSONResponse({"detail": "Không kết nối được backend. Kiểm tra dịch vụ và thử lại."}, status_code=503)

    async def chunks():
        try:
            async for chunk in response.aiter_bytes():
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    forwarded = {key: response.headers[key] for key in ("content-type", "www-authenticate", "retry-after")
                 if key in response.headers}
    forwarded.update({"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    if browser_session and 'set-cookie' in response.headers:
        forwarded['set-cookie'] = response.headers['set-cookie']
    return StreamingResponse(chunks(), status_code=response.status_code, headers=forwarded)


class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def install_portal(app, *, monitoring=False):
    app.mount("/portal-assets", NoCacheStaticFiles(directory=PORTAL_DIR), name="portal-assets")
    if monitoring:
        app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="lab-static")

    @app.get("/lab/chapter7", response_class=HTMLResponse, include_in_schema=False)
    def chapter7():
        if monitoring and os.getenv('NETOPS_ENABLE_LAB_UI','0') != '1':
            raise HTTPException(404, 'Not found')
        page = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
        banner = ('<aside style="padding:12px 24px;background:#fff3cd;color:#493700;font:14px system-ui">'
                  '<strong>Khu vực Lab · Chương 7</strong> — Bài thực hành có thể sử dụng dữ liệu mô phỏng. '
                  '<a href="/">Về cổng quản trị</a> · <a href="/lab/guide">Tài liệu thực hành</a></aside>')
        return page.replace("<body>", "<body>" + banner, 1)

    @app.get("/lab/guide", response_class=PlainTextResponse, include_in_schema=False)
    def lab_guide():
        if monitoring and os.getenv('NETOPS_ENABLE_LAB_UI','0') != '1':
            raise HTTPException(404, 'Not found')
        return (ROOT / "docs" / "CHUONG_7_LAP_TRINH_MANG.md").read_text(encoding="utf-8")

    if monitoring:
        @app.api_route("/api/v1/{path:path}", methods=["GET", "POST"], include_in_schema=False)
        async def lab_proxy(request: Request, path: str):
            if os.getenv('NETOPS_ENABLE_LAB_UI','0') != '1':
                raise HTTPException(404, 'Not found')
            return await proxy_request(request, os.getenv("FRONTEND_BASE_URL", "http://127.0.0.1:3000"))
    else:
        @app.api_route("/api/v2/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
        async def monitor_proxy(request: Request, path: str):
            return await proxy_request(request, os.getenv("MONITOR_BASE_URL", "http://127.0.0.1:8010"), browser_session=True)
