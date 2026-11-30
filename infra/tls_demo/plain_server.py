"""Plaintext TCP server for Group 5 before-TLS Wireshark comparison.

Listens on loopback (default 127.0.0.1:8440) and exchanges synthetic JSON
diagnostic payloads in clear text so Wireshark can inspect readable data
before TLS encryption is enabled.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
from datetime import datetime, timezone

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8440


def handle_client(conn: socket.socket, peer: tuple[str, int]) -> None:
    """Read one JSON line from client and send a synthetic plaintext response."""
    with conn:
        raw = conn.recv(4096)
        if not raw:
            return
        text = raw.decode("utf-8", errors="replace").strip()
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = {"raw_message": text}

        print(f"[PLAIN SERVER] Received from {peer}: {payload}", flush=True)

        response = {
            "transport": "plaintext-tcp",
            "encrypted": False,
            "server_time_utc": datetime.now(timezone.utc).isoformat(),
            "received": payload,
            "diagnostic_result": {
                "simulated": True,
                "target": payload.get("target", "lms.demo.local"),
                "status": "ok",
                "summary": "PLAINTEXT_RESPONSE_VISIBLE_IN_WIRESHARK",
            },
        }
        conn.sendall((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))


def run_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, max_requests: int = 0) -> None:
    """Start the plaintext TCP server. max_requests=0 runs until Ctrl+C."""
    served = 0
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(5)
        print(
            f"[PLAIN SERVER] Listening on {host}:{port} (NO TLS - plaintext demo only)",
            flush=True,
        )
        while True:
            try:
                conn, peer = srv.accept()
            except KeyboardInterrupt:
                print("\n[PLAIN SERVER] Stopped.", flush=True)
                break
            handle_client(conn, peer)
            served += 1
            if max_requests > 0 and served >= max_requests:
                break


def main() -> int:
    parser = argparse.ArgumentParser(description="Plaintext TCP demo server (before TLS).")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--max-requests",
        type=int,
        default=0,
        help="Stop after serving N requests (0 = run continuously).",
    )
    args = parser.parse_args()
    run_server(host=args.host, port=args.port, max_requests=args.max_requests)
    return 0


if __name__ == "__main__":
    sys.exit(main())
