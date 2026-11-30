"""Group 1: NetOps Assistant Frontend Service.
Provides the web user interface and proxies/generates SSE chat streams.
"""
import os
from pathlib import Path
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from shared.contracts import ChatRequest, SSE_HEADERS, sse, VERSION
from shared.mock_stream import local_events
from shared.config import read_mode

app = FastAPI(title="NetOps UI - Group 1 Frontend", version=VERSION)
MODE = read_mode("FRONTEND_MODE")
AGENT_URL = os.getenv("AGENT_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

@app.get("/health")
def health():
    return {"status": "ok", "service": "frontend", "mode": MODE, "contract_version": VERSION}

@app.get("/", response_class=HTMLResponse)
def index():
    return Path(__file__).with_name("index.html").read_text(encoding="utf-8")

@app.post("/api/v1/chat")
async def chat(req: ChatRequest, request: Request):
    async def proxy():
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                async with client.stream("POST", AGENT_URL + "/api/v1/chat", json=req.model_dump()) as res:
                    res.raise_for_status()
                    async for chunk in res.aiter_bytes():
                        if await request.is_disconnected():
                            return
                        yield chunk
        except httpx.HTTPError:
            yield sse("error", {"code": "AGENT_UNAVAILABLE", "message": "Không kết nối được Agent."})
            yield sse("done", {"status": "error"})

    return StreamingResponse(
        proxy() if MODE == "connected" else local_events(req),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "3000"))
    host = os.getenv("HOST", "127.0.0.1")
    print(f"Starting NetOps Assistant Frontend on http://{host}:{port} (MODE={MODE})")
    uvicorn.run("services.frontend.main:app", host=host, port=port, reload=True)
