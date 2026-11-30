"""Optional HTTPS Reverse Proxy for NetOps Assistant WebApp (SSE-safe, no buffering).

Terminates TLS 1.2+/1.3 on https://127.0.0.1:3443 and forwards requests to the
Frontend service (default http://127.0.0.1:3000), preserving Server-Sent Events
(SSE) streaming without response buffering (`X-Accel-Buffering: no`).

Note:
  - Per `infra/README.md` and `docs/00_HANDOFF_CHECKLIST.md`, HTTPS for WebApp
    is OPTIONAL and does NOT replace the standalone TLS Client/Server demo in
    `infra/tls_demo/`.
  - Requires generated certificates from `python infra/tls_demo/generate_certs.py`.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CERT = BASE_DIR.parent / "tls_demo" / "certs" / "server.crt"
DEFAULT_KEY = BASE_DIR.parent / "tls_demo" / "certs" / "server.key"


def create_proxy_app(upstream_url: str) -> FastAPI:
    """Create a FastAPI reverse proxy app that streams SSE responses chunk-by-chunk."""
    upstream = upstream_url.rstrip("/")
    app = FastAPI(title="NetOps Optional HTTPS SSE Reverse Proxy")

    @app.get("/proxy-health")
    def proxy_health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "https_sse_proxy",
            "upstream": upstream,
            "sse_buffering": False,
        }

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"])
    async def forward(full_path: str, request: Request) -> Response:
        target_url = f"{upstream}/{full_path}"
        if request.url.query:
            target_url = f"{target_url}?{request.url.query}"

        body = await request.body()
        fwd_headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in {"host", "content-length", "connection"}
        }

        is_sse_endpoint = full_path.endswith("api/v1/chat")
        if is_sse_endpoint:
            async def stream_upstream():
                try:
                    async with httpx.AsyncClient(timeout=None, trust_env=False) as client:
                        async with client.stream(
                            request.method,
                            target_url,
                            content=body,
                            headers=fwd_headers,
                        ) as upstream_resp:
                            async for chunk in upstream_resp.aiter_bytes():
                                if await request.is_disconnected():
                                    return
                                yield chunk
                except httpx.HTTPError as exc:
                    err_event = (
                        "event: error\n"
                        f'data: {{"code":"UPSTREAM_UNAVAILABLE","message":"HTTPS proxy cannot reach frontend: {exc}"}}\n\n'
                        "event: done\n"
                        'data: {"status":"error"}\n\n'
                    )
                    yield err_event.encode("utf-8")

            return StreamingResponse(
                stream_upstream(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        try:
            async with httpx.AsyncClient(timeout=15.0, trust_env=False) as client:
                upstream_resp = await client.request(
                    request.method,
                    target_url,
                    content=body,
                    headers=fwd_headers,
                )
        except httpx.HTTPError as exc:
            return JSONResponse(
                status_code=502,
                content={"error": "UPSTREAM_UNAVAILABLE", "detail": str(exc)},
            )

        resp_headers = {
            k: v
            for k, v in upstream_resp.headers.items()
            if k.lower() not in {"content-encoding", "transfer-encoding", "connection", "content-length"}
        }
        return Response(
            content=upstream_resp.content,
            status_code=upstream_resp.status_code,
            headers=resp_headers,
        )

    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="Optional HTTPS Reverse Proxy for NetOps WebApp (no SSE buffering).")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=3443)
    parser.add_argument(
        "--upstream",
        default=os.getenv("UPSTREAM_FRONTEND_URL", "http://127.0.0.1:3000"),
        help="Upstream Frontend HTTP URL (default: http://127.0.0.1:3000).",
    )
    parser.add_argument("--cert", type=Path, default=DEFAULT_CERT)
    parser.add_argument("--key", type=Path, default=DEFAULT_KEY)
    args = parser.parse_args()

    if not args.cert.is_file() or not args.key.is_file():
        print(
            f"[ERROR] Missing cert/key ({args.cert}, {args.key}). "
            "Run `python infra/tls_demo/generate_certs.py` first.",
            file=sys.stderr,
        )
        return 1

    print(
        f"[HTTPS PROXY] Serving https://{args.host}:{args.port} -> {args.upstream} (SSE buffering disabled)",
        flush=True,
    )
    app = create_proxy_app(args.upstream)
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        ssl_certfile=str(args.cert),
        ssl_keyfile=str(args.key),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
