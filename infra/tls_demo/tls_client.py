"""Strict TLS 1.2+/1.3 client for Group 5 security demonstration.

Always verifies both the server certificate chain against the configured CA
and the server hostname (SAN). Certificate verification is NEVER disabled.
"""

from __future__ import annotations

import argparse
import json
import socket
import ssl
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CA_CERT = BASE_DIR / "certs" / "ca.crt"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8443


def build_strict_client_ssl_context(cafile: Path = DEFAULT_CA_CERT) -> ssl.SSLContext:
    """Create a strict client SSLContext enforcing CA trust, hostname check, and TLS 1.2+."""
    if not cafile.is_file():
        raise FileNotFoundError(
            f"CA certificate not found: {cafile}. "
            "Run `python infra/tls_demo/generate_certs.py` first."
        )
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(cafile))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


def send_tls_request(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    server_hostname: str = "localhost",
    cafile: Path = DEFAULT_CA_CERT,
    message: str = "TLS_ENCRYPTED_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443",
    target: str = "lms.demo.local",
    timeout: float = 5.0,
) -> dict[str, object]:
    """Connect over strict TLS, verify certificate + hostname, and exchange synthetic JSON."""
    ssl_ctx = build_strict_client_ssl_context(cafile=cafile)
    payload = {
        "request_id": "g5-tls-demo-01",
        "command": "check_port",
        "target": target,
        "port": 443,
        "message": message,
        "simulated": True,
    }
    raw_req = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")

    with socket.create_connection((host, port), timeout=timeout) as raw_sock:
        with ssl_ctx.wrap_socket(raw_sock, server_hostname=server_hostname) as tls_sock:
            peer_cert = tls_sock.getpeercert()
            tls_version = tls_sock.version()
            cipher = tls_sock.cipher()

            tls_sock.sendall(raw_req)
            raw_resp = tls_sock.recv(4096)

    response = json.loads(raw_resp.decode("utf-8").strip())
    return {
        "tls_version": tls_version,
        "cipher_suite": cipher[0] if cipher else None,
        "peer_subject": peer_cert.get("subject") if peer_cert else None,
        "peer_issuer": peer_cert.get("issuer") if peer_cert else None,
        "peer_san": peer_cert.get("subjectAltName") if peer_cert else None,
        "peer_not_after": peer_cert.get("notAfter") if peer_cert else None,
        "response": response,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict TLS 1.2+/1.3 demo client (after TLS).")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--server-hostname",
        default="localhost",
        help="Expected TLS SNI and certificate hostname to verify (default: localhost).",
    )
    parser.add_argument("--cafile", type=Path, default=DEFAULT_CA_CERT)
    parser.add_argument("--target", default="lms.demo.local")
    parser.add_argument(
        "--message",
        default="TLS_ENCRYPTED_DIAGNOSTIC_PAYLOAD: check lms.demo.local port 443",
    )
    args = parser.parse_args()

    try:
        result = send_tls_request(
            host=args.host,
            port=args.port,
            server_hostname=args.server_hostname,
            cafile=args.cafile,
            message=args.message,
            target=args.target,
        )
    except ssl.SSLCertVerificationError as exc:
        print(
            "[TLS CLIENT] REJECTED INVALID CERTIFICATE (expected for T12 invalid-cert tests):\n"
            f"  verify_code : {exc.verify_code}\n"
            f"  verify_msg  : {exc.verify_message}\n"
            f"  detail      : {exc}",
            file=sys.stderr,
        )
        return 2
    except ssl.SSLError as exc:
        print(f"[TLS CLIENT] TLS handshake failed: {exc}", file=sys.stderr)
        return 3

    print("[TLS CLIENT] STRICT TLS VERIFICATION PASSED")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
