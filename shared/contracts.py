from __future__ import annotations
from typing import Literal, Any, Optional
from pydantic import BaseModel, Field, ConfigDict
import json

VERSION = "0.1"

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ChatRequest(StrictModel):
    question: str = Field(min_length=1, max_length=2000)

class ToolCall(StrictModel):
    name: Literal["ping_host", "dns_lookup", "check_port", "read_log"]
    arguments: dict[str, Any]

class ToolResult(StrictModel):
    name: str
    ok: bool
    simulated: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None

class PlanRequest(StrictModel):
    question: str = Field(min_length=1, max_length=2000)
    allowed_tools: list[str]

class PlanResponse(StrictModel):
    calls: list[ToolCall] = Field(max_length=3)

class AnswerRequest(StrictModel):
    question: str = Field(min_length=1, max_length=2000)
    results: list[ToolResult] = Field(max_length=3)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
