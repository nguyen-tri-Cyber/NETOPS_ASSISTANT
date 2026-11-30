"""Group 4 AI Agent Service - Orchestrator & SSE Streaming API."""
import uuid
import logging
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

from shared.contracts import ChatRequest, ToolResult, sse, SSE_HEADERS, VERSION
from shared.mock_stream import local_events
from shared.config import read_mode

from services.agent.llm_client import request_plan, stream_answer, LLMGatewayError
from services.agent.tool_handler import ALLOWED_TOOLS, validate_tool_plan, ToolValidationError
from services.agent.mcp_client import execute_mcp_tool, MCPExecutionError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("netops.agent")

app = FastAPI(title="NetOps Agent starter", version=VERSION)
MODE = read_mode("AGENT_MODE")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "agent",
        "mode": MODE,
        "contract_version": VERSION,
    }


async def integrated_events(req: ChatRequest, request: Request):
    rid = str(uuid.uuid4())
    yield sse("meta", {"request_id": rid, "simulated": True, "contract_version": VERSION})

    try:
        async with httpx.AsyncClient() as client:
            # Bước 1: Lấy kế hoạch gọi tool từ LLM Gateway
            plan = await request_plan(client, req.question, ALLOWED_TOOLS)

            # Bước 2: Kiểm tra whitelist và giới hạn số lượng tool
            validated_calls = validate_tool_plan(plan.calls)

            # Bước 3: Thực thi tuần tự từng tool qua MCP Server
            results: list[ToolResult] = []
            for idx, call in enumerate(validated_calls):
                if await request.is_disconnected():
                    logger.info("[%s] Client ngắt kết nối khi đang chạy tool.", rid)
                    return

                cid = f"call-{idx + 1}"
                yield sse("tool_start", {"call_id": cid, **call.model_dump()})

                tool_result = await execute_mcp_tool(client, cid, call)
                results.append(tool_result)

                yield sse("tool_result", {"call_id": cid, **tool_result.model_dump()})

            # Bước 4: Gửi kết quả tool cho LLM Gateway và stream câu trả lời về Frontend
            async for chunk in stream_answer(client, req.question, results, request):
                if await request.is_disconnected():
                    logger.info("[%s] Client ngắt kết nối khi đang stream câu trả lời.", rid)
                    return
                yield sse(chunk["event"], chunk["data"])

            yield sse("done", {"status": "ok"})

    except (LLMGatewayError, ToolValidationError, MCPExecutionError) as err:
        logger.warning("[%s] Lỗi nghiệp vụ (%s): %s", rid, err.code, err.message)
        yield sse("error", {"code": err.code, "message": err.message})
        yield sse("done", {"status": "error"})
    except Exception as exc:
        logger.exception("[%s] Lỗi hệ thống không xác định: %s", rid, exc)
        yield sse("error", {"code": "INTERNAL_ERROR", "message": "Lỗi nội bộ dịch vụ AI Agent."})
        yield sse("done", {"status": "error"})


@app.post("/api/v1/chat")
async def chat(req: ChatRequest, request: Request):
    generator = integrated_events(req, request) if MODE == "connected" else local_events(req)
    return StreamingResponse(generator, media_type="text/event-stream", headers=SSE_HEADERS)