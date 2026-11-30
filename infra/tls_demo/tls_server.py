"""TLS 1.2+/1.3 TCP server for Group 5 security demonstration.

Supports loading valid and intentionally invalid certificate profiles so clients
can demonstrate both encrypted communication and strict certificate rejection:
  - valid      : server.crt / server.key
  - wrong-host : wrong_host.crt / wrong_host.key
  - untrusted  : untrusted_server.crt / untrusted_server.key
  - expired    : expired_server.crt / expired_server.key
"""

from __future__ import annotations

import argparse
import json
import socket
import ssl
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CERTS_DIR = BASE_DIR / "certs"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8443

PROFILE_FILES: dict[str, tuple[str, str]] = {
    "valid": ("server.crt", "server.key"),
    "wrong-host": ("wrong_host.crt", "wrong_host.key"),
    "untrusted": ("untrusted_server.crt", "untrusted_server.key"),
    "expired": ("expired_server.crt", "expired_server.key"),
}


def build_server_ssl_context(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    """Create a hardened TLS server SSLContext enforcing TLS 1.2+."""
    if not cert_path.is_file() or not key_path.is_file():
        raise FileNotFoundError(
            f"Certificate or key not found: cert={cert_path}, key={key_path}. "
            "Run `python infra/tls_demo/generate_certs.py` first."
        )
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx


def resolve_profile_paths(
    profile: str,
    certs_dir: Path = DEFAULT_CERTS_DIR,
    cert: Path | None = None,
    key: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve certificate and key paths from explicit flags or a named profile."""
    if cert and key:
        return cert, key
    if profile not in PROFILE_FILES:
        raise ValueError(f"Unknown profile '{profile}'. Choose from: {', '.join(PROFILE_FILES)}")
    cert_name, key_name = PROFILE_FILES[profile]
    return certs_dir / cert_name, certs_dir / key_name


def handle_tls_client(raw_conn: socket.socket, peer: tuple[str, int], ssl_ctx: ssl.SSLContext, profile: str) -> None:
    """Perform TLS handshake, read one JSON request, and return an encrypted JSON reply."""
    try:
        with ssl_ctx.wrap_socket(raw_conn, server_side=True) as tls_conn:
            protocol = tls_conn.version()
            cipher = tls_conn.cipher()
            raw = tls_conn.recv(4096)
            if not raw:
                return
            text = raw.decode("utf-8", errors="replace").strip()
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                payload = {"raw_message": text}

            print(
                f"[TLS SERVER:{profile}] Handshake OK ({protocol}, cipher={cipher[0] if cipher else 'unknown'}) "
                f"from {peer}: {payload}",
                flush=True,
            )

            response = {
                "transport": "tls-tcp",
                "encrypted": True,
                "tls_version": protocol,
                "cipher_suite": cipher[0] if cipher else None,
                "cert_profile": profile,
                "server_time_utc": datetime.now(timezone.utc).isoformat(),
                "received": payload,
                "diagnostic_result": {
                    "simulated": True,
                    "target": payload.get("target", "lms.demo.local"),
                    "status": "ok",
                    "summary": "TLS_ENCRYPTED_RESPONSE_PROTECTED_ON_WIRE",
                },
            }
            tls_conn.sendall((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))
    except (ssl.SSLError, ConnectionResetError, BrokenPipeError) as exc:
        # Expected when a strict client rejects an invalid/untrusted/expired certificate.
        print(f"[TLS SERVER:{profile}] Handshake rejected/aborted by {peer}: {exc}", flush=True)
    finally:
        raw_conn.close()


def run_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    profile: str = "valid",
    certs_dir: Path = DEFAULT_CERTS_DIR,
    cert: Path | None = None,
    key: Path | None = None,
    max_requests: int = 0,
) -> None:
    """Start the TLS server on loopback."""
    cert_path, key_path = resolve_profile_paths(profile, certs_dir=certs_dir, cert=cert, key=key)
    ssl_ctx = build_server_ssl_context(cert_path, key_path)
    served = 0

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(5)
        print(
            f"[TLS SERVER:{profile}] Listening on {host}:{port} using cert={cert_path.name}",
            flush=True,
        )
        while True:
            try:
                conn, peer = srv.accept()
            except KeyboardInterrupt:
                print(f"\n[TLS SERVER:{profile}] Stopped.", flush=True)
                break
            handle_tls_client(conn, peer, ssl_ctx, profile)
            served += 1
            if max_requests > 0 and served >= max_requests:
                break


def main() -> int:
    parser = argparse.ArgumentParser(description="TLS 1.2+/1.3 demo server (after TLS).")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--profile",
        choices=list(PROFILE_FILES.keys()),
        default="valid",
        help="Certificate profile to serve (default: valid).",
    )
    parser.add_argument("--certs-dir", type=Path, default=DEFAULT_CERTS_DIR)
    parser.add_argument("--cert", type=Path, default=None, help="Custom server certificate path.")
    parser.add_argument("--key", type=Path, default=None, help="Custom server private key path.")
    parser.add_argument("--max-requests", type=int, default=0)
    args = parser.parse_args()

    run_server(
        host=args.host,
        port=args.port,
        profile=args.profile,
        certs_dir=args.certs_dir,
        cert=args.cert,
        key=args.key,
        max_requests=args.max_requests,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
