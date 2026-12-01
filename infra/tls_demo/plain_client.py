"""Plaintext TCP client for Group 5 before-TLS Wireshark comparison.

Sends a synthetic diagnostic payload over unencrypted TCP so Wireshark
(filter: `tcp.port == 8440`) clearly shows the plaintext payload on the wire.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8440


def send_plaintext_request(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    message: str = "PLAINTEXT_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443",
    target: str = "lms.demo.local",
    timeout: float = 5.0,
) -> dict[str, object]:
    """Send a synthetic JSON request over plaintext TCP and parse the JSON reply."""
    payload = {
        "request_id": "g5-plain-demo-01",
        "command": "check_port",
        "target": target,
        "port": 443,
        "message": message,
        "simulated": True,
    }
    raw_req = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")

    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.sendall(raw_req)
        raw_resp = sock.recv(4096)

    response = json.loads(raw_resp.decode("utf-8").strip())
    return response


def main() -> int:
    parser = argparse.ArgumentParser(description="Plaintext TCP demo client (before TLS).")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--target", default="lms.demo.local")
    parser.add_argument(
        "--message",
        default="PLAINTEXT_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443",
    )
    args = parser.parse_args()

    response = send_plaintext_request(
        host=args.host,
        port=args.port,
        message=args.message,
        target=args.target,
    )
    print("[PLAIN CLIENT] Connected WITHOUT TLS (plaintext visible on wire)")
    print(json.dumps(response, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
