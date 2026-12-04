"""Bounded network checks. Resolve once and connect only to a validated IP."""
import asyncio
import os
import socket
import ssl
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from services.mcp_tools.config import Settings
from services.mcp_tools.security import resolve_host_addresses, validate_address_scope
from services.mcp_tools.tools import dns_lookup_impl, ping_host_impl
from shared.tool_errors import DiagnosticError


@dataclass(frozen=True)
class ProbeResult:
    ok: bool
    latency_ms: float | None = None
    http_status: int | None = None
    cert_expires_at: datetime | None = None
    error_code: str | None = None
    detail: str | None = None
    check_duration_ms: float | None = None
    packets_sent: int | None = None
    echo_replies: int | None = None
    icmp_no_reply_percent: float | None = None
    sample_complete: bool | None = None


def _remaining(deadline: float) -> float:
    seconds = deadline - time.perf_counter()
    if seconds <= 0:
        raise TimeoutError("Probe deadline exceeded")
    return seconds


def _http_or_tls(host: str, ip: str, port: int, path: str, timeout: float, kind: str,
                 method: str = "HEAD", deadline: float | None = None) -> ProbeResult:
    started = time.perf_counter()
    deadline = deadline if deadline is not None else started + timeout
    while True:
        raw = sock = None
        try:
            raw = sock = socket.create_connection((ip, port), timeout=_remaining(deadline))
            expiry = None
            if kind in ("https", "tls"):
                context = ssl.create_default_context(cafile=os.environ.get("MONITOR_CA_FILE") or None)
                raw.settimeout(_remaining(deadline))
                sock = context.wrap_socket(raw, server_hostname=host)
                cert = sock.getpeercert()
                if cert.get("notAfter"):
                    expiry = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc)
            if kind == "tls":
                _remaining(deadline)
                return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2), cert_expires_at=expiry)
            request = f"{method} {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\nUser-Agent: NetOps-Monitor/2\r\n\r\n"
            sock.settimeout(_remaining(deadline))
            sock.sendall(request.encode("ascii"))
            line = bytearray()
            while len(line) < 128:
                sock.settimeout(_remaining(deadline))
                char = sock.recv(1)
                if not char or char == b"\n":
                    break
                line.extend(char)
            _remaining(deadline)
            parts = line.decode("ascii", errors="replace").strip().split(" ", 2)
            if len(parts) < 2 or not parts[0].startswith("HTTP/"):
                return ProbeResult(False, error_code="INVALID_HTTP_RESPONSE")
            status = int(parts[1])
            if status in (405, 501) and method == "HEAD":
                method = "GET"
                continue
            return ProbeResult(200 <= status < 400, round((time.perf_counter() - started) * 1000, 2), status, expiry,
                               None if 200 <= status < 400 else "HTTP_STATUS")
        finally:
            if sock is not None:
                sock.close()
            if raw is not None and raw is not sock:
                raw.close()


def _dns_server_check(ip: str, port: int, name: str, timeout: float) -> ProbeResult:
    """Query a configured DNS server directly; no recursive OS resolver fallback."""
    labels = name.rstrip(".").split(".")
    if not labels or any(not label or len(label.encode("ascii")) > 63 for label in labels):
        return ProbeResult(False, error_code="DNS_NAME_INVALID")
    qname = b"".join(bytes([len(label)]) + label.encode("ascii") for label in labels) + b"\0"
    txid = os.urandom(2)
    packet = txid + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x00\x00" + qname + b"\x00\x01\x00\x01"
    started = time.perf_counter()
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(packet, (ip, port))
        response, peer = sock.recvfrom(512)
    if peer[0] != ip or len(response) < 12 or response[:2] != txid:
        return ProbeResult(False, error_code="DNS_INVALID_RESPONSE")
    rcode = response[3] & 0x0F
    answers = int.from_bytes(response[6:8], "big")
    ok = rcode == 0 and answers > 0
    return ProbeResult(ok, round((time.perf_counter() - started) * 1000, 2),
                       error_code=None if ok else f"DNS_RCODE_{rcode}" if rcode else "DNS_NO_ANSWER")


async def probe(device, settings: Settings | None = None) -> ProbeResult:
    if not device.authorized or not device.enabled:
        return ProbeResult(False, error_code="NOT_AUTHORIZED")
    cfg = settings or Settings.from_env()
    started = time.perf_counter()
    web_deadline = started + device.timeout_seconds if device.service_type in ("http", "https", "tls") else None
    try:
        dns_timeout = min(cfg.dns_timeout_sec, _remaining(web_deadline)) if web_deadline is not None else cfg.dns_timeout_sec
        addresses = await asyncio.wait_for(asyncio.to_thread(resolve_host_addresses, device.host), dns_timeout)
        scope = getattr(device, 'target_scope', 'network')
        if scope == 'public_web':
            if device.service_type not in ('http', 'https', 'tls'):
                raise ValueError('Website công khai chỉ hỗ trợ HTTP, HTTPS hoặc TLS.')
            # Validate every DNS answer, then connect to the same pinned IP below.
            # Private destinations still require the existing explicit CIDR policy.
            if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved or
                                    getattr(ip, 'is_site_local', False) for ip in addresses):
                raise ValueError('Đích website công khai phải chỉ trả địa chỉ IP Internet; DNS chứa địa chỉ nội bộ hoặc không hợp lệ.')
        elif scope == 'network':
            validate_address_scope(addresses, cfg.allowed_networks)
        else:
            raise ValueError('Phạm vi giám sát không hợp lệ.')
        ip = str(next((a for a in addresses if a.version == 4), addresses[0]))
        kind = device.service_type
        if kind == "dns":
            if device.port:
                query_name = device.path.lstrip("/") or device.host
                return await asyncio.wait_for(asyncio.to_thread(_dns_server_check, ip, device.port,
                                                                 query_name, device.timeout_seconds), device.timeout_seconds + 1)
            await dns_lookup_impl(device.host, cfg)
            return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2))
        if kind == "icmp":
            ping_settings = replace(cfg, ping_timeout_sec=min(device.timeout_seconds, cfg.ping_timeout_sec))
            result = await ping_host_impl(ip, 1, ping_settings)
            return ProbeResult(bool(result["reachable"]), result.get("rtt_ms") if result["reachable"] else None,
                               error_code=None if result["reachable"] else "ICMP_UNREACHABLE",
                               check_duration_ms=round((time.perf_counter() - started) * 1000, 2),
                               packets_sent=result.get('packets_sent'), echo_replies=result.get('echo_replies'),
                               icmp_no_reply_percent=result.get('icmp_no_reply_percent'),
                               sample_complete=result.get('sample_complete'))
        port = device.port or (443 if kind == "https" else 80)
        if kind == "tcp":
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), device.timeout_seconds)
                writer.close()
                await writer.wait_closed()
                return ProbeResult(True, round((time.perf_counter() - started) * 1000, 2))
            except (OSError, asyncio.TimeoutError):
                return ProbeResult(False, round((time.perf_counter() - started) * 1000, 2), error_code="TCP_UNAVAILABLE")
        remaining = _remaining(web_deadline)
        result = await asyncio.wait_for(asyncio.to_thread(_http_or_tls, device.host, ip, port, device.path,
                                                         remaining, kind, "HEAD", web_deadline), remaining)
        _remaining(web_deadline)
        return replace(result, check_duration_ms=round((time.perf_counter() - started) * 1000, 2))
    except ssl.SSLCertVerificationError:
        return ProbeResult(False, error_code="TLS_CERT_INVALID")
    except socket.gaierror:
        return ProbeResult(False, error_code="DNS_RESOLUTION_FAILED", detail="Không phân giải được tên miền; kiểm tra hostname hoặc DNS.")
    except DiagnosticError as exc:
        return ProbeResult(False, error_code=exc.code, detail=str(exc))
    except ValueError as exc:
        return ProbeResult(False, error_code="TARGET_REJECTED", detail=str(exc)[:240])
    except (asyncio.TimeoutError, TimeoutError, socket.timeout):
        return ProbeResult(False, error_code="TIMEOUT", check_duration_ms=round((time.perf_counter() - started) * 1000, 2))
    except (OSError, ssl.SSLError):
        return ProbeResult(False, error_code="NETWORK_ERROR")
