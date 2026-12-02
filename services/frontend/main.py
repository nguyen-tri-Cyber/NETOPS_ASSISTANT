"""NetOps Assistant Frontend Service.
Provides the web user interface and proxies/generates realistic SSE chat streams.
"""
import os
import uuid
import asyncio
from pathlib import Path
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from shared.contracts import ChatRequest, PlanRequest, AnswerRequest, SSE_HEADERS, sse, VERSION
from shared.mock_stream import local_events as original_local_events
from shared.fixtures import TOOLS, plan, call_tool, answer, HOST
from shared.config import read_mode
from services.frontend.portal_routes import install_portal, portal_html

app = FastAPI(title="NetOps Assistant - Intelligent Network Operations AI", version=VERSION)
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
MODE = read_mode("FRONTEND_MODE")
AGENT_URL = os.getenv("AGENT_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
LLM_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
TOOLS_URL = os.getenv("TOOLS_BASE_URL", "http://127.0.0.1:8002").rstrip("/")
ALLOWED = [t["name"] for t in TOOLS]
install_portal(app)

async def realistic_streaming_events(req: ChatRequest):
    """Generates realistic step-by-step tool executions and streaming AI response."""
    rid = str(uuid.uuid4())
    yield sse("meta", {"request_id": rid, "simulated": True, "contract_version": VERSION})
    await asyncio.sleep(0.08)

    # 1. Determine tool plan according to question
    tool_plan = plan(PlanRequest(question=req.question, allowed_tools=ALLOWED)).calls
    results = []

    # 2. Execute tools step-by-step with real-time feedback
    for i, call in enumerate(tool_plan):
        cid = f"call-{i+1}"
        yield sse("tool_start", {"call_id": cid, **call.model_dump()})
        await asyncio.sleep(0.18)

        # Execute mock tool with rich realistic telemetry
        r = call_tool(call.name, call.arguments)
        
        # Enrich data with realistic network telemetry if default fixture data is minimal
        enriched_data = dict(r.data)
        if call.name == "ping_host":
            enriched_data.setdefault("packet_loss", "0%")
            enriched_data.setdefault("ttl", 64)
            enriched_data.setdefault("packets_transmitted", 4)
            enriched_data.setdefault("packets_received", 4)
            enriched_data.setdefault("rtt_min_avg_max", "11.2/12.4/13.8 ms")
        elif call.name == "dns_lookup":
            enriched_data.setdefault("dns_server", "8.8.8.8 (Google DNS)")
            enriched_data.setdefault("record_type", "A")
            enriched_data.setdefault("ttl_seconds", 300)
            enriched_data.setdefault("resolved_ip", enriched_data.get("ip", "192.0.2.10"))
        elif call.name == "check_port":
            enriched_data.setdefault("protocol", "TCP")
            port = call.arguments.get("port", 443)
            enriched_data.setdefault("service_name", "HTTPS / SSL" if port == 443 else f"Port {port}")
            enriched_data.setdefault("connection_state", "CLOSED / CONNECTION_REFUSED" if not enriched_data.get("open") else "OPEN")
        elif call.name == "read_log":
            enriched_data.setdefault("log_type", "syslog / nginx_error.log")
            enriched_data.setdefault("error_code", "ERR_CONNECTION_REFUSED")
            enriched_data.setdefault("timestamp", "2026-11-30 21:42:10 UTC")

        enriched_result = r.model_copy(update={"data": enriched_data})
        results.append(enriched_result)
        yield sse("tool_result", {"call_id": cid, **enriched_result.model_dump()})
        await asyncio.sleep(0.15)

    # 3. Stream AI Diagnostic Answer word by word
    # Baseline fixture answer contains [MÔ PHỎNG] for smoke test compatibility
    raw_answer = answer(AnswerRequest(question=req.question, results=results))
    words = raw_answer.split(" ")

    for i, word in enumerate(words):
        yield sse("delta", {"text": (" " if i else "") + word})
        await asyncio.sleep(0.02)

    # 4. Stream final usage and done events
    yield sse("usage", {
        "input_tokens": 128 + len(req.question) // 4,
        "output_tokens": len(words) * 2,
        "cost_usd": None,
        "simulated": True
    })
    yield sse("done", {"status": "ok"})


@app.get("/health")
def health():
    return {"status": "ok", "service": "frontend", "mode": MODE, "contract_version": VERSION}


@app.get("/api/v1/status")
async def service_status():
    """Aggregate read-only health/mode status of downstream services without exposing secrets."""
    frontend_info = {"status": "ok", "service": "frontend", "mode": MODE, "contract_version": VERSION}
    if MODE == "mock":
        return {
            "mode": MODE,
            "simulated": True,
            "services": {
                "frontend": frontend_info,
                "agent": {"status": "standalone-mock", "mode": "mock"},
                "llm_gateway": {"status": "standalone-mock", "mode": "mock"},
                "mcp_tools": {"status": "standalone-mock", "mode": "mock"},
            },
        }

    async def probe(client: httpx.AsyncClient, url: str) -> dict:
        try:
            resp = await client.get(f"{url}/health")
            resp.raise_for_status()
            payload = resp.json()
            return {
                "status": payload.get("status", "ok"),
                "mode": payload.get("mode", "unknown"),
                "contract_version": payload.get("contract_version"),
            }
        except httpx.HTTPError:
            return {"status": "unreachable", "mode": "unknown"}

    async with httpx.AsyncClient(timeout=httpx.Timeout(1.5, connect=1.0), trust_env=False) as client:
        agent_s, llm_s, tools_s = await asyncio.gather(
            probe(client, AGENT_URL),
            probe(client, LLM_URL),
            probe(client, TOOLS_URL),
        )
    return {
        "mode": MODE,
        "simulated": MODE != "real",
        "services": {
            "frontend": frontend_info,
            "agent": agent_s,
            "llm_gateway": llm_s,
            "mcp_tools": tools_s,
        },
    }

@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(portal_html(), headers={"Cache-Control": "no-store"})

@app.post("/api/v1/chat")
async def chat(req: ChatRequest, request: Request):
    async def proxy():
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=5), trust_env=False) as client:
                async with client.stream("POST", AGENT_URL + "/api/v1/chat", json=req.model_dump()) as res:
                    res.raise_for_status()
                    async for chunk in res.aiter_bytes():
                        if await request.is_disconnected():
                            return
                        yield chunk
        except httpx.HTTPError:
            yield sse("error", {"code": "AGENT_UNAVAILABLE", "message": "Không kết nối được dịch vụ AI Agent backend."})
            yield sse("done", {"status": "error"})

    return StreamingResponse(
        proxy() if MODE in ("connected", "real") else realistic_streaming_events(req),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "3005"))
    host = os.getenv("HOST", "127.0.0.1")
    print(f"NetOps Assistant Enterprise UI starting on http://{host}:{port} (MODE={MODE})")
    uvicorn.run("services.frontend.main:app", host=host, port=port, reload=True)
