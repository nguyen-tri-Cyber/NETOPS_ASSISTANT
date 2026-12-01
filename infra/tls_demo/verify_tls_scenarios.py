"""Automated verification runner for Group 5 TLS & wire-visibility scenarios.

Runs 5 self-contained loopback scenarios without altering system network config:
  1. Plaintext TCP via wire-tap relay -> confirms payload IS readable in raw TCP bytes
  2. Valid TLS 1.2+/1.3 via wire-tap relay -> confirms handshake succeeds & payload is NOT readable
  3. Untrusted CA certificate -> confirms strict client REJECTS certificate
  4. Wrong-hostname certificate -> confirms strict client REJECTS hostname mismatch
  5. Expired certificate -> confirms strict client REJECTS expired certificate
"""

from __future__ import annotations

import socket
import ssl
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from infra.tls_demo.generate_certs import DEFAULT_CERTS_DIR, generate_all_certs
from infra.tls_demo.plain_client import send_plaintext_request
from infra.tls_demo.plain_server import handle_client as handle_plain_client
from infra.tls_demo.tls_client import send_tls_request
from infra.tls_demo.tls_server import (
    build_server_ssl_context,
    handle_tls_client,
    resolve_profile_paths,
)


@dataclass
class ScenarioResult:
    scenario_id: str
    name: str
    expected: str
    actual: str
    passed: bool


class LoopbackWireTap:
    """Transparent local TCP relay that records raw client->server & server->client wire bytes."""

    def __init__(self, upstream_host: str, upstream_port: int) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.captured_c2s = bytearray()
        self.captured_s2c = bytearray()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(1)
        self.port = self._sock.getsockname()[1]
        self._thread = threading.Thread(target=self._serve_once, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _pipe(self, src: socket.socket, dst: socket.socket, sink: bytearray) -> None:
        try:
            while True:
                chunk = src.recv(4096)
                if not chunk:
                    break
                sink.extend(chunk)
                dst.sendall(chunk)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    def _serve_once(self) -> None:
        try:
            client_sock, _ = self._sock.accept()
            with client_sock, socket.create_connection((self.upstream_host, self.upstream_port), timeout=5.0) as up:
                t1 = threading.Thread(target=self._pipe, args=(client_sock, up, self.captured_c2s), daemon=True)
                t2 = threading.Thread(target=self._pipe, args=(up, client_sock, self.captured_s2c), daemon=True)
                t1.start()
                t2.start()
                t1.join(timeout=5.0)
                t2.join(timeout=5.0)
        finally:
            self._sock.close()

    def join(self) -> None:
        self._thread.join(timeout=5.0)


def _start_single_plain_server() -> tuple[int, threading.Thread]:
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def worker() -> None:
        try:
            conn, peer = srv.accept()
            handle_plain_client(conn, peer)
        finally:
            srv.close()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return port, thread


def _start_single_tls_server(profile: str, certs_dir: Path) -> tuple[int, threading.Thread]:
    cert_path, key_path = resolve_profile_paths(profile, certs_dir=certs_dir)
    ssl_ctx = build_server_ssl_context(cert_path, key_path)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]

    def worker() -> None:
        try:
            conn, peer = srv.accept()
            handle_tls_client(conn, peer, ssl_ctx, profile)
        finally:
            srv.close()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return port, thread


def run_all_scenarios(certs_dir: Path = DEFAULT_CERTS_DIR) -> list[ScenarioResult]:
    """Generate test certs if needed and execute all 5 TLS security scenarios."""
    if not (certs_dir / "ca.crt").is_file() or not (certs_dir / "expired_server.crt").is_file():
        generate_all_certs(certs_dir=certs_dir, quiet=True)

    ca_cert = certs_dir / "ca.crt"
    results: list[ScenarioResult] = []

    # Scenario 1: Plaintext TCP wire visibility.
    plain_marker = "PLAINTEXT_DIAGNOSTIC_PAYLOAD"
    srv_port, srv_thread = _start_single_plain_server()
    tap = LoopbackWireTap("127.0.0.1", srv_port)
    tap.start()
    plain_resp = send_plaintext_request(host="127.0.0.1", port=tap.port, message=plain_marker)
    tap.join()
    srv_thread.join(timeout=5.0)
    wire_ascii = tap.captured_c2s.decode("utf-8", errors="replace")
    plain_visible = plain_marker in wire_ascii and plain_resp.get("encrypted") is False
    results.append(
        ScenarioResult(
            scenario_id="T11-A",
            name="Plaintext TCP (Before TLS)",
            expected="Payload readable in clear text on wire",
            actual=f"Captured {len(tap.captured_c2s)}B c2s; marker_in_plaintext={plain_marker in wire_ascii}",
            passed=plain_visible,
        )
    )

    # Scenario 2: Valid TLS 1.2+/1.3 wire encryption + strict CA/hostname check.
    tls_marker = "TLS_ENCRYPTED_DIAGNOSTIC_PAYLOAD"
    srv_port, srv_thread = _start_single_tls_server("valid", certs_dir)
    tap = LoopbackWireTap("127.0.0.1", srv_port)
    tap.start()
    tls_resp = send_tls_request(
        host="127.0.0.1",
        port=tap.port,
        server_hostname="localhost",
        cafile=ca_cert,
        message=tls_marker,
    )
    tap.join()
    srv_thread.join(timeout=5.0)
    raw_wire = bytes(tap.captured_c2s + tap.captured_s2c)
    marker_hidden = tls_marker.encode("utf-8") not in raw_wire
    has_tls_handshake_record = len(tap.captured_c2s) > 0 and tap.captured_c2s[0] == 0x16
    tls_ok = (
        marker_hidden
        and has_tls_handshake_record
        and tls_resp["response"]["encrypted"] is True
        and tls_resp["tls_version"] in ("TLSv1.2", "TLSv1.3")
    )
    results.append(
        ScenarioResult(
            scenario_id="T11-B",
            name="Valid TLS Connection (After TLS)",
            expected="Strict CA+hostname OK; TLS handshake record (0x16); payload unreadable on wire",
            actual=(
                f"Protocol={tls_resp['tls_version']}, cipher={tls_resp['cipher_suite']}, "
                f"wire={len(raw_wire)}B, first_byte=0x{tap.captured_c2s[0]:02x}, marker_hidden={marker_hidden}"
            ),
            passed=tls_ok,
        )
    )

    # Scenarios 3–5: Invalid certificates MUST be rejected without disabling verification.
    invalid_cases = [
        ("T12-A", "Untrusted CA Certificate", "untrusted", "localhost", "self-signed / unknown CA rejected"),
        ("T12-B", "Wrong Hostname Certificate", "wrong-host", "localhost", "hostname mismatch rejected"),
        ("T12-C", "Expired Certificate", "expired", "localhost", "expired certificate rejected"),
    ]
    for scenario_id, label, profile, hostname, expected_desc in invalid_cases:
        srv_port, srv_thread = _start_single_tls_server(profile, certs_dir)
        rejected = False
        actual_msg = "UNEXPECTEDLY ACCEPTED"
        try:
            send_tls_request(
                host="127.0.0.1",
                port=srv_port,
                server_hostname=hostname,
                cafile=ca_cert,
            )
        except ssl.SSLCertVerificationError as exc:
            rejected = True
            actual_msg = f"Rejected: {exc.verify_message} (code={exc.verify_code})"
        finally:
            srv_thread.join(timeout=5.0)

        results.append(
            ScenarioResult(
                scenario_id=scenario_id,
                name=label,
                expected=expected_desc,
                actual=actual_msg,
                passed=rejected,
            )
        )

    return results


def main() -> int:
    results = run_all_scenarios()
    print("\n=== GROUP 5 TLS VERIFICATION SUMMARY ===")
    all_passed = True
    for item in results:
        status = "PASS" if item.passed else "FAIL"
        all_passed = all_passed and item.passed
        print(f"[{status}] {item.scenario_id} | {item.name}")
        print(f"       Expected: {item.expected}")
        print(f"       Actual  : {item.actual}")

    print("\nRESULT:", "ALL TLS SCENARIOS PASSED" if all_passed else "SOME SCENARIOS FAILED")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
