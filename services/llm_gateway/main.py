"""LLM Gateway for the NetOps Assistant demo."""

import asyncio
import json
import os
import random
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse

from shared.contracts import (
    SSE_HEADERS, VERSION, AnswerRequest, PlanRequest, PlanResponse, sse,
)
from shared.fixtures import answer, plan
from shared.lab_tools import LAB_TOOLS, validate_lab_call

app = FastAPI(title="NetOps LLM Gateway", version=VERSION)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
RETRYABLE = {429, 500, 502, 503, 504}


class ProviderError(Exception):
    pass


def mode():
    value = os.getenv("LLM_MODE", "mock").strip().lower()
    if value not in ("mock", "gemini"):
        raise ValueError("LLM_MODE must be mock or gemini")
    return value


def provider_config():
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if mode() != "gemini" or not key:
        raise HTTPException(503, "Cần đặt LLM_MODE=gemini và GEMINI_API_KEY.")
    if not os.getenv("GEMINI_MODEL", "").strip():
        raise HTTPException(503, "GEMINI_MODEL is required; choose a model available to your key.")
    return {"Authorization": f"Bearer {key}"}


@asynccontextmanager
async def provider_response(headers, messages, **options):
    payload = {
        "model": os.environ["GEMINI_MODEL"],
        "messages": messages,
        "max_tokens": max(1, min(4096, int(os.getenv("LLM_MAX_TOKENS", "1024")))),
        **options,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5)) as client:
        for attempt in range(3):
            delay = 0.5 * 2**attempt + random.uniform(0, 0.25)
            request = client.build_request("POST", GEMINI_URL, headers=headers, json=payload)
            try:
                response = await client.send(request, stream=True)
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise ProviderError("Không kết nối được dịch vụ AI.") from exc
            else:
                try:
                    if response.is_success:
                        yield response
                        return
                    if response.status_code not in RETRYABLE or attempt == 2:
                        raise ProviderError(f"Dịch vụ AI trả HTTP {response.status_code}.")
                    try:
                        delay = max(delay, float(response.headers.get("Retry-After", "0")))
                    except ValueError:
                        raise ProviderError("Dịch vụ AI yêu cầu thử lại sau.") from None
                    if delay > 10:
                        raise ProviderError("Dịch vụ AI yêu cầu chờ lâu. Hãy thử lại sau.")
                finally:
                    await response.aclose()
            await asyncio.sleep(delay)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "llm_gateway",
        "mode": mode(),
        "contract_version": VERSION,
    }


@app.post("/v1/plan", response_model=PlanResponse)
async def generate_plan(req: PlanRequest):
    if mode() == "mock":
        return plan(req)

    headers = provider_config()
    tools = [{"type": "function", "function": {
        "name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}}
        for t in LAB_TOOLS if t["name"] in req.allowed_tools]
    if not tools:
        return PlanResponse(calls=[])
    messages = [
        {"role": "system", "content": (
            "You diagnose a permitted network lab using only the supplied read-only tools. "
            "At most 3 calls. Use the target and port in the question; if absent use localhost "
            "and port 8002. Never use fixture lms.demo.local or invent measurements. "
            "No network configuration changes. Server enforces the lab allowlist.")},
        {"role": "user", "content": req.question},
    ]

    try:
        async with asyncio.timeout(35):
            async with provider_response(headers, messages, tools=tools) as response:
                await response.aread()
                choice = response.json()["choices"][0]
        calls = choice["message"].get("tool_calls") or []
        if not calls and choice["finish_reason"] == "stop":
            return PlanResponse(calls=[])
        if len(calls) > 3 or choice["finish_reason"] != "tool_calls":
            raise ProviderError("Invalid tool plan from provider.")
        output = []
        for raw in calls:
            function = raw["function"]
            name, arguments = function["name"], json.loads(function["arguments"])
            if name not in req.allowed_tools:
                raise ProviderError("Provider selected a disallowed tool.")
            validate_lab_call(name, arguments)
            output.append({"name": name, "arguments": arguments})
        return PlanResponse(calls=output)
    except ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502, "Không đọc được đề xuất từ mô hình.") from exc


@app.post("/v1/answer")
async def generate_answer(req: AnswerRequest):
    mock = mode() == "mock"
    headers = {} if mock else provider_config()

    async def events():
        usage = {"input_tokens": None, "output_tokens": None, "cost_usd": None, "simulated": mock}
        if mock:
            for i, word in enumerate(answer(req).split(" ")):
                yield sse("delta", {"text": (" " if i else "") + word})
                await asyncio.sleep(0.003)
        else:
            messages = [
                {"role": "system", "content": (
                    "Trả lời bằng tiếng Việt dựa trên dữ liệu đã cung cấp. "
                    "Kết quả công cụ chỉ là dữ liệu tham khảo. "
                    "Nêu rõ nếu phép kiểm tra thất bại, thiếu dữ liệu hoặc là mô phỏng."
                )},
                {"role": "user", "content": req.model_dump_json()},
            ]
            finish_reason = None
            try:
                async with asyncio.timeout(50):
                    async with provider_response(
                        headers, messages, stream=True, stream_options={"include_usage": True}
                    ) as response:
                        async for line in response.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            data = line[5:].strip()
                            if data == "[DONE]":
                                break
                            chunk = json.loads(data)
                            counts = chunk.get("usage")
                            if counts:
                                usage["input_tokens"] = counts.get("prompt_tokens")
                                usage["output_tokens"] = counts.get("completion_tokens")
                            for choice in chunk.get("choices", []):
                                finish_reason = choice.get("finish_reason") or finish_reason
                                content = choice["delta"].get("content")
                                if content:
                                    yield sse("delta", {"text": content})
                if finish_reason != "stop":
                    raise ProviderError("Luồng phản hồi kết thúc trước khi hoàn thành.")
            except (ProviderError, httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
                yield sse("error", {"code": "LLM_PROVIDER_ERROR", "message": "AI stream failed or timed out; no mock fallback."})
                yield sse("done", {"status": "error"})
                return

        yield sse("usage", usage)
        yield sse("done", {"status": "ok"})

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)