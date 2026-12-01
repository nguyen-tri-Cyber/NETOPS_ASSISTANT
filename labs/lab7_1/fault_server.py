"""Simulated HTTP LLM server for Lab 7.1 fault-injection (429 / 503 / Retry-After)."""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class FaultServerState:
    def __init__(self, sequence: list[int] | None = None, retry_after: str = "0.25",
                 seed: int | None = None, random_fail_prob: float = 0.0):
        self.sequence = list(sequence or [429, 503])
        self.retry_after = retry_after
        self.rng = random.Random(seed)
        self.random_fail_prob = random_fail_prob
        self.lock = threading.Lock()
        self.requests: list[dict[str, Any]] = []

    def next_status(self) -> int:
        with self.lock:
            idx = len(self.requests)
            if idx < len(self.sequence):
                status = self.sequence[idx]
            elif self.random_fail_prob > 0 and self.rng.random() < self.random_fail_prob:
                status = self.rng.choice([429, 503])
            else:
                status = 200
            self.requests.append({"attempt": idx + 1, "ts": time.monotonic(), "status": status})
            return status


def start_fault_server(state: FaultServerState, host: str = "127.0.0.1", port: int = 0):
    """Start an in-process threaded HTTP server returning scripted 429/503 then 200 OK."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            req_json = json.loads(raw_body.decode("utf-8") or "{}")
            status = state.next_status()
            if status in (429, 503):
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                if status == 429 and state.retry_after:
                    self.send_header("Retry-After", state.retry_after)
                self.end_headers()
                self.wfile.write(json.dumps({"error": {"code": status, "message": f"Simulated {status}"}}).encode("utf-8"))
                return

            if status >= 400:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": {"code": status, "message": f"Non-retryable {status}"}}).encode("utf-8"))
                return

            if req_json.get("stream"):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.end_headers()
                for token in ("Kết nối ", "thành công ", "sau retry."):
                    frame = f'data: {json.dumps({"choices": [{"delta": {"content": token}, "finish_reason": None}]}, ensure_ascii=False)}\n\n'
                    self.wfile.write(frame.encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(0.01)
                self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\n')
                self.wfile.write(b'data: {"choices":[],"usage":{"prompt_tokens":24,"completion_tokens":8}}\n\n')
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
                return

            payload = {
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Simulated OK after retry"}}],
                "usage": {"prompt_tokens": 24, "completion_tokens": 5},
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab 7.1 Fault-Injection HTTP LLM Server")
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument("--sequence", default="429,503", help="Comma-separated initial status codes before 200")
    parser.add_argument("--retry-after", default="0.3")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    seq = [int(x.strip()) for x in args.sequence.split(",") if x.strip()]
    state = FaultServerState(sequence=seq, retry_after=args.retry_after, seed=args.seed)
    server, _ = start_fault_server(state, port=args.port)
    print(f"Fault server listening on http://127.0.0.1:{server.server_address[1]} (sequence={seq})", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
