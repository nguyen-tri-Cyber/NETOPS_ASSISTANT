"""Bounded network checks. Resolve once and connect only to a validated IP."""
import asyncio
import http.client
import os
import socket
import ssl
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from services.mcp_tools.config import Settings
from services.mcp_tools.security import resolve_host_addresses, validate_address_scope
from services.mcp_tools.tools import dns_lookup_impl, ping_host_impl


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    latency_ms: float | None = None
    http_status: int | None = None
    cert_expires_at: datetime | None = None
    error_code: str | None = None
    detail: str | None = None


def _http_or_tls(host: str, ip: str, port: int, path: str, timeout: float, kind: str) -> ProbeResult:
    started = time.perf_counter()
    raw = socket.create_connection((ip, port), timeout=timeout)
    raw.settimeout(timeout)
    try:
        sock = raw
        expiry = None
        if kind in ("https", "tls"):
            context = ssl.create_default_context(cafile=os.environ.get("MONITOR_CA_FILE") or None)
            sock = context.wrap_socket(raw, server_hostname=host)
            cert = sock.getpeercert()
            if cert.get("notAfter"):
                expiry = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc)
        if kind == "tls":
            return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2), cert_expires_at=expiry)
        request = f"HEAD {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nUser-Agent: NetOps-Monitor/2\r\n\r\n"
        sock.sendall(request.encode("ascii"))
        line = bytearray()
        while len(line) < 128:
            char = sock.recv(1)
            if not char or char == b"\n":
                break
            line.extend(char)
        parts = line.decode("ascii", errors="replace").strip().split(" ", 2)
        if len(parts) < 2 or not parts[0].startswith("HTTP/"):
            return ProbeResult(False, error_code="INVALID_HTTP_RESPONSE")
        status = int(parts[1])
        return ProbeResult(200 <= status < 400, round((time.perf_counter() - started) * 1000, 2), status, expiry,
                           None if 200 <= status < 400 else "HTTP_STATUS")
    finally:
        sock.close()


async def probe(device, settings: Settings | None = None) -> ProbeResult:
    if not device.authorized or not device.enabled:
        return ProbeResult(False, error_code="NOT_AUTHORIZED")
    cfg = settings or Settings.from_env()
    started = time.perf_counter()
    try:
        addresses = await asyncio.wait_for(asyncio.to_thread(resolve_host_addresses, device.host), cfg.dns_timeout_sec)
        validate_address_scope(addresses, cfg.allowed_networks)
        ip = str(next((a for a in addresses if a.version == 4), addresses[0]))
        kind = device.service_type
        if kind == "dns":
            await dns_lookup_impl(device.host, cfg)
            return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2))
        if kind == "icmp":
            result = await ping_host_impl(device.host, 1, cfg)
            return ProbeResult(bool(result["reachable"]), round((time.perf_counter() - started) * 1000, 2),
                               error_code=None if result["reachable"] else "ICMP_UNREACHABLE")
        port = device.port or (443 if kind == "https" else 80)
        if kind == "tcp":
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), device.timeout_seconds)
                writer.close()
                await writer.wait_closed()
                return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2))
            except (OSError, asyncio.TimeoutError):
                return ProbeResult(False, round((time.perf_counter() - started) * 1000, 2), error_code="TCP_UNAVAILABLE")
        return await asyncio.wait_for(asyncio.to_thread(_http_or_tls, device.host, ip, port, device.path,
                                                       device.timeout_seconds, kind), device.timeout_seconds + 1)
    except (ValueError, socket.gaierror) as exc:
        return ProbeResult(False, error_code="TARGET_REJECTED", detail=str(exc)[:240])
    except ssl.SSLCertVerificationError:
        return ProbeResult(False, error_code="TLS_CERT_INVALID")
    except (asyncio.TimeoutError, TimeoutError, socket.timeout):
        return ProbeResult(False, error_code="TIMEOUT")
    except (OSError, ssl.SSLError):
        return ProbeResult(False, error_code="NETWORK_ERROR")
