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

    # 4. Local fault-injection server: 401 Unauthorized must NOT retry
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

    evidence_dir = ROOT / "labs" / "lab7_1" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "real_non_stream": asdict(m_non_stream),
        "real_stream": asdict(m_stream),
        "fault_retry_429_503": asdict(m_retry),
        "fault_401_no_retry": {
            "passed": no_retry_401_ok,
            "server_request_count": len(unauth_state.requests),
        },
    }
    (evidence_dir / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        "# Báo cáo kết quả Lab 7.1 — LLM HTTP, SSE Streaming & Retry/Backoff",
        "",
        f"- Thời điểm chạy: `{summary['generated_at_utc']}`",
        f"- Model thật: `{model}` (API key đọc từ biến môi trường / `.env`, không ghi vào báo cáo)",
        "",
        "## 1. Bảng số đo thực tế",
        "",
        "| Kịch bản | Chế độ | Model / Server | TTFT (ms) | Tổng thời gian (ms) | Input tokens | Output tokens | Chi phí USD | Số lần gọi |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
        f"| Non-stream thật | non-stream | `{m_non_stream.model}` | N/A | {m_non_stream.total_ms} | {m_non_stream.input_tokens} | {m_non_stream.output_tokens} | `null` (chưa cấu hình đơn giá) | {m_non_stream.attempts} |",
        f"| SSE Stream thật | stream | `{m_stream.model}` | {m_stream.ttft_ms} | {m_stream.total_ms} | {m_stream.input_tokens} | {m_stream.output_tokens} | `null` (chưa cấu hình đơn giá) | {m_stream.attempts} |",
        f"| Mô phỏng 429→503→200 | stream (local fault server) | `{m_retry.model}` | {m_retry.ttft_ms} | {m_retry.total_ms} | {m_retry.input_tokens} | {m_retry.output_tokens} | {m_retry.cost_usd} (đơn giá minh họa 0.10/0.40 USD/1M) | {m_retry.attempts} |",
        "",
        "## 2. Chi tiết thử lại (Exponential Backoff + Jitter + Retry-After)",
        "",
        "| Lần thử | HTTP Status | Thời gian chờ trước khi thử lại (s) | Ghi chú |",
        "|---:|---:|---:|---|",
    ]
    for r in m_retry.retries:
        md_lines.append(f"| {r.attempt} | {r.status_code} | {r.wait_sec} | {r.error} |")
    md_lines.extend([
        "",
        f"- Kiểm chứng lỗi không thử lại (`401 Unauthorized`): **{'PASS' if no_retry_401_ok else 'FAIL'}** "
        f"(server nhận đúng `{len(unauth_state.requests)}` request, dừng ngay không retry).",
        "",
        "## 3. Trích xuất nội dung phản hồi thật",
        "",
        f"- **Non-stream:** {m_non_stream.text.strip()}",
        f"- **Stream SSE:** {m_stream.text.strip()[:300]}...",
    ])
    (evidence_dir / "REPORT.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Wrote {evidence_dir / 'REPORT.md'} and metrics.json")
    return 0 if no_retry_401_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
