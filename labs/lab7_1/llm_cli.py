"""Lab 7.1 Console Client: non-stream, SSE streaming TTFT/total latency, retry+backoff+jitter, and usage/cost logging."""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.config import load_local_env

DEFAULT_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
RETRYABLE_CODES = {429, 500, 502, 503, 504}


@dataclass
class RetryAttempt:
    attempt: int
    status_code: int | None
    error: str | None
    wait_sec: float


@dataclass
class CallMetrics:
    mode: str
    model: str
    text: str
    input_tokens: int | None
    output_tokens: int | None
    ttft_ms: float | None
    total_ms: float
    cost_usd: float | None
    attempts: int
    retries: list[RetryAttempt] = field(default_factory=list)


def resolve_api_key(use_dotenv: bool = False) -> str:
    for var in ("LLM_API_KEY", "GEMINI_API_KEY"):
        if var in os.environ and os.environ[var].strip():
            return os.environ[var].strip()
    if use_dotenv:
        local = load_local_env()
        for var in ("LLM_API_KEY", "GEMINI_API_KEY"):
            if local.get(var, "").strip():
                return local[var].strip()
    raise RuntimeError("Thiếu LLM_API_KEY hoặc GEMINI_API_KEY trong môi trường.")


def resolve_model(explicit: str | None, use_dotenv: bool = False) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    if os.getenv("GEMINI_MODEL", "").strip():
        return os.environ["GEMINI_MODEL"].strip()
    if use_dotenv:
        local = load_local_env()
        if local.get("GEMINI_MODEL", "").strip():
            return local["GEMINI_MODEL"].strip()
    raise RuntimeError("Thiếu GEMINI_MODEL.")


def estimate_cost_usd(
    input_tokens: int | None,
    output_tokens: int | None,
    input_per_1m_usd: float | None = None,
    output_per_1m_usd: float | None = None,
) -> float | None:
    if input_tokens is None and output_tokens is None:
        return None
    if input_per_1m_usd is None and output_per_1m_usd is None:
        return None
    return round(
        ((input_tokens or 0) * (input_per_1m_usd or 0.0)
         + (output_tokens or 0) * (output_per_1m_usd or 0.0)) / 1_000_000,
        8,
    )


@contextmanager
def open_with_retry(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    stream: bool = False,
    max_retries: int = 3,
    base_delay: float = 0.3,
    jitter_max: float = 0.15,
    rng: random.Random | None = None,
):
    """Send POST with exponential backoff + jitter, honoring Retry-After; never retries 400/401/403/404."""
    rand = rng or random.Random()
    retries: list[RetryAttempt] = []
    for attempt in range(max_retries + 1):
        req = client.build_request("POST", url, headers=headers, json=payload)
        try:
            resp = client.send(req, stream=stream)
        except httpx.TransportError as exc:
            if attempt >= max_retries:
                retries.append(RetryAttempt(attempt + 1, None, str(exc), 0.0))
                raise RuntimeError(f"Transport failed after {attempt + 1} attempts: {exc}") from exc
            delay = base_delay * (2 ** attempt) + rand.uniform(0.0, jitter_max)
            retries.append(RetryAttempt(attempt + 1, None, type(exc).__name__, round(delay, 4)))
            time.sleep(delay)
            continue

        if resp.is_success:
            try:
                yield resp, retries
            finally:
                resp.close()
            return

        status = resp.status_code
        retry_after_raw = resp.headers.get("Retry-After")
        resp.close()

        if status not in RETRYABLE_CODES or attempt >= max_retries:
            retries.append(RetryAttempt(attempt + 1, status, f"HTTP {status}", 0.0))
            raise httpx.HTTPStatusError(
                f"Provider returned HTTP {status} (retries={len(retries)})",
                request=req,
                response=resp,
            )

        backoff = base_delay * (2 ** attempt) + rand.uniform(0.0, jitter_max)
        if retry_after_raw is not None:
            try:
                backoff = max(backoff, float(retry_after_raw))
            except ValueError:
                pass
        retries.append(RetryAttempt(attempt + 1, status, f"HTTP {status}", round(backoff, 4)))
        time.sleep(backoff)


def run_chat_call(
    *,
    url: str,
    api_key: str,
    model: str,
    question: str,
    stream: bool,
    max_tokens: int = 512,
    max_retries: int = 3,
    base_delay: float = 0.3,
    jitter_max: float = 0.15,
    input_cost_per_1m: float | None = None,
    output_cost_per_1m: float | None = None,
    timeout_sec: float = 30.0,
    seed: int | None = 42,
) -> CallMetrics:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": "Bạn là trợ lý quản trị mạng, trả lời ngắn gọn bằng tiếng Việt."},
            {"role": "user", "content": question},
        ],
    }
    if stream:
        payload["stream"] = True
        payload["stream_options"] = {"include_usage": True}

    rng = random.Random(seed) if seed is not None else random.Random()
    started = time.monotonic()
    ttft_ms: float | None = None
    chunks: list[str] = []
    in_tok: int | None = None
    out_tok: int | None = None

    with httpx.Client(timeout=timeout_sec, trust_env=False) as client:
        with open_with_retry(
            client, url, headers, payload,
            stream=stream, max_retries=max_retries,
            base_delay=base_delay, jitter_max=jitter_max, rng=rng,
        ) as (resp, retries):
            if stream:
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if raw == "[DONE]":
                        break
                    obj = json.loads(raw)
                    usage = obj.get("usage")
                    if usage:
                        in_tok = usage.get("prompt_tokens")
                        out_tok = usage.get("completion_tokens")
                    for choice in obj.get("choices", []):
                        piece = (choice.get("delta") or {}).get("content")
                        if piece:
                            if ttft_ms is None:
                                ttft_ms = round((time.monotonic() - started) * 1000, 2)
                            chunks.append(piece)
            else:
                resp.read()
                body = resp.json()
                chunks.append(body["choices"][0]["message"].get("content") or "")
                usage = body.get("usage") or {}
                in_tok = usage.get("prompt_tokens")
                out_tok = usage.get("completion_tokens")

    total_ms = round((time.monotonic() - started) * 1000, 2)
    cost = estimate_cost_usd(in_tok, out_tok, input_cost_per_1m, output_cost_per_1m)
    return CallMetrics(
        mode="stream" if stream else "non-stream",
        model=model,
        text="".join(chunks),
        input_tokens=in_tok,
        output_tokens=out_tok,
        ttft_ms=ttft_ms,
        total_ms=total_ms,
        cost_usd=cost,
        attempts=len(retries) + 1,
        retries=retries,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Lab 7.1 Console LLM Client (non-stream & SSE stream)")
    parser.add_argument("--url", default=os.getenv("LLM_CHAT_URL", DEFAULT_URL))
    parser.add_argument("--model", default=None)
    parser.add_argument("--mode", choices=["non-stream", "stream"], default="stream")
    parser.add_argument("--question", default="Giải thích ngắn gọn 3 bước bắt tay TCP.")
    parser.add_argument("--max-tokens", type=int, default=300)
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--input-cost-per-1m", type=float, default=None)
    parser.add_argument("--output-cost-per-1m", type=float, default=None)
    parser.add_argument("--use-dotenv", action="store_true", help="Fallback to gitignored .env if env vars unset")
    args = parser.parse_args()

    api_key = resolve_api_key(use_dotenv=args.use_dotenv)
    model = resolve_model(args.model, use_dotenv=args.use_dotenv)
    metrics = run_chat_call(
        url=args.url,
        api_key=api_key,
        model=model,
        question=args.question,
        stream=(args.mode == "stream"),
        max_tokens=args.max_tokens,
        max_retries=args.max_retries,
        input_cost_per_1m=args.input_cost_per_1m,
        output_cost_per_1m=args.output_cost_per_1m,
    )
    print(json.dumps(asdict(metrics), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
