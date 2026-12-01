"""Automated Lab 7.1 runner: executes real Gemini non-stream/stream + simulated 429/503/401 retry tests."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from labs.lab7_1.fault_server import FaultServerState, start_fault_server
from labs.lab7_1.llm_cli import DEFAULT_URL, resolve_api_key, resolve_model, run_chat_call


def main() -> int:
    api_key = resolve_api_key(use_dotenv=True)
    model = resolve_model(None, use_dotenv=True)

    # 1. Real Gemini non-streaming
    m_non_stream = run_chat_call(
        url=DEFAULT_URL,
        api_key=api_key,
        model=model,
        question="Cổng 443 dùng cho dịch vụ gì? Trả lời 2 câu ngắn.",
        stream=False,
        max_tokens=256,
    )

    # 2. Real Gemini streaming SSE (measure TTFT & total time)
    m_stream = run_chat_call(
        url=DEFAULT_URL,
        api_key=api_key,
        model=model,
        question="Giải thích ngắn gọn 3 bước bắt tay TCP.",
        stream=True,
        max_tokens=300,
    )

    # 3. Local fault-injection server: 429 (Retry-After=0.25) -> 503 -> 200 OK
    fault_state = FaultServerState(sequence=[429, 503], retry_after="0.25", seed=42)
    srv, _ = start_fault_server(fault_state)
    try:
        fault_url = f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        m_retry = run_chat_call(
            url=fault_url,
            api_key="placeholder-mock-fault-key",
            model="mock-fault-sim",
            question="Retry test",
            stream=True,
            max_retries=3,
            base_delay=0.1,
            jitter_max=0.05,
            input_cost_per_1m=0.10,   # Illustrative example tariff for mock verification
            output_cost_per_1m=0.40,
            seed=42,
        )
    finally:
        srv.shutdown()
        srv.server_close()

    # 4. Local fault-injection server: timeout -> retry -> 200 OK
    timeout_state = FaultServerState(sequence=["timeout"], timeout_sleep=0.35)
    srv_to, _ = start_fault_server(timeout_state)
    try:
        to_url = f"http://127.0.0.1:{srv_to.server_address[1]}/v1/chat/completions"
        m_timeout_retry = run_chat_call(
            url=to_url,
            api_key="placeholder-timeout-key",
            model="mock-fault-sim",
            question="Timeout retry test",
            stream=False,
            max_retries=2,
            base_delay=0.05,
            jitter_max=0.02,
            timeout_sec=0.15,
            seed=42,
        )
    finally:
        srv_to.shutdown()
        srv_to.server_close()

    # 5. Local fault-injection server: 401 Unauthorized must NOT retry
    unauth_state = FaultServerState(sequence=[401, 200])
    srv_401, _ = start_fault_server(unauth_state)
    try:
        unauth_url = f"http://127.0.0.1:{srv_401.server_address[1]}/v1/chat/completions"
        try:
            run_chat_call(
                url=unauth_url,
                api_key="placeholder-invalid-401",
                model="mock-fault-sim",
                question="401 no retry test",
                stream=False,
                max_retries=3,
            )
            no_retry_401_ok = False
        except httpx.HTTPStatusError as exc:
            no_retry_401_ok = exc.response.status_code == 401 and len(unauth_state.requests) == 1
    finally:
        srv_401.shutdown()
        srv_401.server_close()

    # 6. Local fault-injection server: mid-stream drop must NOT replay partial SSE
    drop_state = FaultServerState(sequence=["partial_drop", 200])
    srv_drop, _ = start_fault_server(drop_state)
    try:
        drop_url = f"http://127.0.0.1:{srv_drop.server_address[1]}/v1/chat/completions"
        no_replay_ok = False
        try:
            m_drop = run_chat_call(
                url=drop_url,
                api_key="placeholder-drop-key",
                model="mock-fault-sim",
                question="Partial stream drop test",
                stream=True,
                max_retries=3,
            )
            # If httpx didn't raise, ensure it did not retry (requests == 1) and didn't fabricate tokens
            no_replay_ok = len(drop_state.requests) == 1 and m_drop.output_tokens is None
        except Exception:
            no_replay_ok = len(drop_state.requests) == 1
    finally:
        srv_drop.shutdown()
        srv_drop.server_close()

    # Official Paid Tier reference rates for gemini-3.5-flash-lite from ai.google.dev/gemini-api/docs/pricing
    paid_in_per_1m = 0.30 if "3.5-flash-lite" in model else None
    paid_out_per_1m = 2.50 if "3.5-flash-lite" in model else None
    from labs.lab7_1.llm_cli import estimate_cost_usd
    ns_paid_equiv = estimate_cost_usd(m_non_stream.input_tokens, m_non_stream.output_tokens, paid_in_per_1m, paid_out_per_1m)
    st_paid_equiv = estimate_cost_usd(m_stream.input_tokens, m_stream.output_tokens, paid_in_per_1m, paid_out_per_1m)

    evidence_dir = ROOT / "labs" / "lab7_1" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "pricing_source": "https://ai.google.dev/gemini-api/docs/pricing (gemini-3.5-flash-lite Paid Tier: $0.30/1M in, $2.50/1M out; Free Tier: $0)",
        "real_non_stream": {**asdict(m_non_stream), "paid_tier_equiv_usd": ns_paid_equiv},
        "real_stream": {**asdict(m_stream), "paid_tier_equiv_usd": st_paid_equiv},
        "fault_retry_429_503": asdict(m_retry),
        "fault_retry_timeout": asdict(m_timeout_retry),
        "fault_401_no_retry": {
            "passed": no_retry_401_ok,
            "server_request_count": len(unauth_state.requests),
        },
        "fault_partial_stream_no_replay": {
            "passed": no_replay_ok,
            "server_request_count": len(drop_state.requests),
        },
    }
    (evidence_dir / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        "# Báo cáo kết quả Lab 7.1 — LLM HTTP, SSE Streaming & Retry/Backoff",
        "",
        f"- Thời điểm chạy: `{summary['generated_at_utc']}`",
        f"- Model thật: `{model}` (API key đọc từ biến môi trường / `.env`, không ghi vào báo cáo)",
        f"- Đơn giá tham chiếu chính thức (`ai.google.dev/gemini-api/docs/pricing`): Paid Tier `$0.30 / 1M` input, `$2.50 / 1M` output (Free Tier `$0`).",
        "",
        "## 1. Bảng số đo thực tế",
        "",
        "| Kịch bản | Chế độ | Model / Server | TTFT (ms) | Tổng thời gian (ms) | Input tokens | Output tokens | Chi phí ước tính (Paid Tier equiv USD) | Số lần gọi |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
        f"| Non-stream thật | non-stream | `{m_non_stream.model}` | N/A | {m_non_stream.total_ms} | {m_non_stream.input_tokens} | {m_non_stream.output_tokens} | `{ns_paid_equiv}` (Free Tier: `$0`) | {m_non_stream.attempts} |",
        f"| SSE Stream thật | stream | `{m_stream.model}` | {m_stream.ttft_ms} | {m_stream.total_ms} | {m_stream.input_tokens} | {m_stream.output_tokens} | `{st_paid_equiv}` (Free Tier: `$0`) | {m_stream.attempts} |",
        f"| Mô phỏng 429→503→200 | stream (local fault server) | `{m_retry.model}` | {m_retry.ttft_ms} | {m_retry.total_ms} | {m_retry.input_tokens} | {m_retry.output_tokens} | {m_retry.cost_usd} | {m_retry.attempts} |",
        f"| Mô phỏng Timeout→200 | non-stream (local fault server) | `{m_timeout_retry.model}` | N/A | {m_timeout_retry.total_ms} | {m_timeout_retry.input_tokens} | {m_timeout_retry.output_tokens} | `null` | {m_timeout_retry.attempts} |",
        "",
        "## 2. Chi tiết thử lại (Exponential Backoff + Jitter + Retry-After)",
        "",
        "| Kịch bản | Lần thử | HTTP Status / Lỗi | Thời gian chờ trước khi thử lại (s) | Ghi chú |",
        "|---|---:|---|---:|---|",
    ]
    for r in m_retry.retries:
        md_lines.append(f"| 429/503 | {r.attempt} | {r.status_code} | {r.wait_sec} | {r.error} |")
    for r in m_timeout_retry.retries:
        md_lines.append(f"| Timeout | {r.attempt} | timeout | {r.wait_sec} | {r.error} |")
    md_lines.extend([
        "",
        f"- Kiểm chứng lỗi không thử lại (`401 Unauthorized`): **{'PASS' if no_retry_401_ok else 'FAIL'}** (server nhận `{len(unauth_state.requests)}` request).",
        f"- Kiểm chứng không phát lại SSE khi ngắt giữa luồng (`partial_drop`): **{'PASS' if no_replay_ok else 'FAIL'}** (server nhận `{len(drop_state.requests)}` request, không retry).",
        "",
        "## 3. Trích xuất nội dung phản hồi thật",
        "",
        f"- **Non-stream:** {m_non_stream.text.strip()}",
        f"- **Stream SSE:** {m_stream.text.strip()[:300]}...",
    ])
    (evidence_dir / "REPORT.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {evidence_dir / 'REPORT.md'} and metrics.json")
    return 0 if (no_retry_401_ok and no_replay_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
