from __future__ import annotations
from typing import Literal, Any, Optional
from pydantic import BaseModel, Field, ConfigDict
import json

VERSION = "0.1"
MAX_LIVE_DIAGNOSTICS = 2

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
    max_calls: int = Field(default=3, ge=1, le=3)

class PlanResponse(StrictModel):
    calls: list[ToolCall] = Field(max_length=3)

class ConversationMessage(StrictModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=4000)


class AnswerRequest(StrictModel):
    question: str = Field(min_length=1, max_length=2000)
    results: list[ToolResult] = Field(max_length=3)
    messages: list[ConversationMessage] = Field(default_factory=list, max_length=8)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
