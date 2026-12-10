"""Client giao tiếp với dịch vụ LLM Gateway (Nhóm 2)."""
import json
import os
from typing import AsyncGenerator, Dict, Any, List
import httpx
from fastapi import Request
from shared.contracts import PlanRequest, PlanResponse, AnswerRequest, ToolResult, MAX_LIVE_DIAGNOSTICS
from shared.gateway_auth import gateway_headers

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8001").rstrip("/")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT_SECONDS", "60.0"))


class LLMGatewayError(Exception):
    """Lỗi phát sinh khi giao tiếp với LLM Gateway."""
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


async def request_plan(
    client: httpx.AsyncClient, question: str, allowed_tools: List[str]
) -> PlanResponse:
    """Gọi /v1/plan để lấy kế hoạch gọi công cụ từ LLM."""
    payload = PlanRequest(question=question, allowed_tools=allowed_tools, max_calls=MAX_LIVE_DIAGNOSTICS).model_dump()
    try:
        response = await client.post(
            f"{LLM_BASE_URL}/v1/plan",
            headers=gateway_headers(),
            json=payload,
            timeout=httpx.Timeout(LLM_TIMEOUT, connect=3.0),
        )
        response.raise_for_status()
        return PlanResponse.model_validate(response.json())
    except httpx.TimeoutException as exc:
        raise LLMGatewayError("LLM_TIMEOUT", "LLM Gateway phản hồi quá thời gian cho phép khi lập kế hoạch.") from exc
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise LLMGatewayError("LLM_PLAN_ERROR", "Không nhận được kế hoạch hợp lệ từ LLM Gateway.") from exc


async def stream_answer(
    client: httpx.AsyncClient,
    question: str,
    results: List[ToolResult],
    request: Request,
    real: bool = False,
    messages=None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Gọi /v1/answer và đọc luồng SSE trả về từng event chuẩn hóa."""
    payload = AnswerRequest(question=question, results=results, messages=messages or []).model_dump()
    try:
        async with client.stream(
            "POST",
            f"{LLM_BASE_URL}/v1/answer",
            headers=gateway_headers(),
            json=payload,
            timeout=httpx.Timeout(LLM_TIMEOUT, connect=3.0),
        ) as response:
            response.raise_for_status()
            event = ""
            data_lines: List[str] = []
            finished = False

            async for line in response.aiter_lines():
                if await request.is_disconnected():
                    return

                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
                elif not line:
                    if event and data_lines:
                        parsed_data = json.loads("\n".join(data_lines))
                        if event == "done":
                            if parsed_data.get("status") != "ok":
                                raise LLMGatewayError("LLM_STREAM_FAILED", "LLM Gateway kết thúc luồng với trạng thái lỗi.")
                            finished = True
                            break
                        if event == "error":
                            msg = parsed_data.get("message", "Lỗi từ luồng sinh câu trả lời của LLM.")
                            raise LLMGatewayError("LLM_STREAM_ERROR", msg)
                        if event in ("delta", "usage"):
                            if event == "usage" and real and parsed_data.get("simulated") is not False:
                                raise LLMGatewayError("LLM_MOCK_RESULT", "Gateway trả usage mô phỏng trong chế độ thật.")
                            yield {"event": event, "data": parsed_data}
                    event = ""
                    data_lines = []

            if not finished:
                raise LLMGatewayError("LLM_INCOMPLETE_STREAM", "Luồng phản hồi từ LLM Gateway bị ngắt giữa chừng.")
    except httpx.TimeoutException as exc:
        raise LLMGatewayError("LLM_TIMEOUT", "LLM Gateway quá thời gian phản hồi khi tổng hợp câu trả lời.") from exc
    except LLMGatewayError:
        raise
    except (httpx.HTTPError, json.JSONDecodeError, ValueError, TypeError) as exc:
        raise LLMGatewayError("LLM_ANSWER_ERROR", "Không đọc được luồng trả lời từ LLM Gateway.") from exc
