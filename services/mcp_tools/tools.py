"""Core network diagnostic tools exposed via MCP (Ping, DNS Lookup, TCP Port Check)."""

from __future__ import annotations

import asyncio
import ipaddress
import math
import platform
import re
import socket
import subprocess
import time
from typing import Any

from services.mcp_tools.config import Settings
from services.mcp_tools.security import (
    audit_log,
    redact_sensitive_text,
    resolve_host_addresses,
    validate_address_scope,
    validate_host_syntax,
    validate_log_id,
    validate_port,
)


async def _resolve_allowed(host: str, settings: Settings) -> list[ipaddress._BaseAddress]:
    from shared.tool_errors import DiagnosticError
    cleaned = validate_host_syntax(host)
    try:
        addresses = await asyncio.wait_for(
            asyncio.to_thread(resolve_host_addresses, cleaned), settings.dns_timeout_sec
        )
    except asyncio.TimeoutError as exc:
        raise DiagnosticError('DNS_TIMEOUT') from exc
    except socket.gaierror as exc:
        reason = 'EAI_AGAIN' if exc.errno == socket.EAI_AGAIN else 'EAI_NONAME' if exc.errno == socket.EAI_NONAME else 'EAI_OTHER'
        raise DiagnosticError('DNS_RESOLUTION_FAILED', dns_reason=reason) from exc
    except ValueError as exc:
        raise DiagnosticError('DNS_RESOLUTION_FAILED') from exc
    try:
        validate_address_scope(addresses, settings.allowed_networks)
    except ValueError as exc:
        raise DiagnosticError('TARGET_REJECTED') from exc
    return addresses


def _preferred_ip(addresses: list[ipaddress._BaseAddress]) -> str:
    return str(next((ip for ip in addresses if ip.version == 4), addresses[0]))


def _run_ping_subprocess(ip: str, count: int, timeout_sec: float) -> subprocess.CompletedProcess[str]:
    """Execute system ping without shell=True to prevent command injection."""
    is_windows = platform.system().lower() == "windows"
    count_flag = "-n" if is_windows else "-c"
    timeout_flag = "-w" if is_windows else "-W"
    timeout_val = str(int(timeout_sec * 1000)) if is_windows else str(max(1, int(timeout_sec)))

    cmd = ["ping", count_flag, str(count), timeout_flag, timeout_val, ip]
    return subprocess.run(
        cmd,
        shell=False,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout_sec,
    )


def _ping_reachable(proc: subprocess.CompletedProcess[str], ip: str) -> bool:
    """Windows can exit 0 for an ICMP unreachable error; require an echo reply."""
    if proc.returncode != 0:
        return False
    if platform.system().lower() != "windows":
        return True
    output = proc.stdout or ""
    if ipaddress.ip_address(ip).version == 4:
        return re.search(r"\bTTL\s*=\s*\d+", output, re.IGNORECASE) is not None
    # IPv6 replies on Windows omit TTL. Match a timing field on the address line,
    # rather than localized words such as 'Reply' or the summary's return code.
    return any(ip.lower() in line.lower() and re.search(
        r"[=<]\s*\d+(?:[.,]\d+)?\s*(?:ms|мс)\b", line, re.IGNORECASE
    ) for line in output.splitlines())


def _ping_rtt_ms(output: str, ip: str) -> float | None:
    """Mean of echo-reply timings; '<1ms' uses its conservative upper bound."""
    samples = []
    for line in output.splitlines():
        if ip.lower() not in line.lower():
            continue
        match = re.search(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*(?:ms|мс)\b", line, re.IGNORECASE)
        if match:
            samples.append(float(match.group(1).replace(',', '.')))
    return round(sum(samples) / len(samples), 6) if samples else None


def _ping_packet_stats(output: str, ip: str) -> dict[str, Any]:
    unknown = {'packets_sent':None, 'echo_replies':None, 'icmp_no_reply_percent':None}
    if platform.system().lower() == 'windows':
        # Summary labels are localized; the ordered numeric fields are stable.
        summary = re.search(r'=\s*(\d+)[^\n=]*=\s*\d+[^\n=]*=\s*\d+[^\n]*%', output)
        if not summary:
            return unknown
        sent = int(summary.group(1))
        # Windows counts ICMP unreachable messages as received; only count echoes.
        replies = sum(ip.lower() in line.lower() and bool(re.search(
            r'\bTTL\s*=\s*\d+|[=<]\s*\d+(?:[.,]\d+)?\s*(?:ms|мс)\b', line, re.IGNORECASE
        )) for line in output.splitlines())
    else:
        summary = re.search(r'(\d+)\s+packets transmitted,\s*(\d+)\s+(?:packets )?received', output)
        if not summary:
            return unknown
        sent, replies = map(int, summary.groups())
    if sent <= 0 or not 0 <= replies <= sent:
        return unknown
    return {'packets_sent':sent, 'echo_replies':replies,
            'icmp_no_reply_percent':round(100 * (sent - replies) / sent, 2)}


async def ping_host_impl(host: str, count: int, settings: Settings) -> dict[str, Any]:
    """Ping an allowed host and return reachability status and output."""
    try:
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 4:
            raise ValueError("Tham số count phải là số nguyên từ 1 đến 4.")
        ip = _preferred_ip(await _resolve_allowed(host, settings))
    except Exception as exc:
        audit_log("ping_host", {"host": host, "count": count}, "rejected", str(exc))
        raise
    safe_count = count

    try:
        proc = await asyncio.to_thread(
            _run_ping_subprocess, ip, safe_count, settings.ping_timeout_sec
        )
        reachable = _ping_reachable(proc, ip)
        statistics = _ping_packet_stats(proc.stdout or "", ip)
        output = (proc.stdout or proc.stderr or "").strip()[-800:]
        result = {
            "host": host,
            "resolved_ip": ip,
            "count": safe_count,
            "reachable": reachable,
            "rtt_ms": _ping_rtt_ms(proc.stdout or "", ip) if reachable else None,
            **statistics,
            "sample_complete": statistics['packets_sent'] == safe_count,
            "returncode": proc.returncode,
            "output": output,
        }
        audit_log("ping_host", {"host": host, "ip": ip, "count": safe_count}, "ok", f"reachable={reachable}")
        return result
    except subprocess.TimeoutExpired as exc:
        audit_log("ping_host", {"host": host, "ip": ip}, "timeout", str(exc))
        return {
            "host": host,
            "resolved_ip": ip,
            "count": safe_count,
            "reachable": False,
            "returncode": -1,
            "rtt_ms": None,
            "packets_sent": None,
            "echo_replies": None,
            "icmp_no_reply_percent": None,
            "sample_complete": False,
            "output": f"Ping quá thời gian chờ ({settings.ping_timeout_sec}s).",
        }
    except OSError as exc:
        audit_log("ping_host", {"host": host, "ip": ip}, "error", str(exc))
        from shared.tool_errors import DiagnosticError
        raise DiagnosticError('TOOL_EXECUTION_FAILED') from exc


async def dns_lookup_impl(name: str, settings: Settings) -> dict[str, Any]:
    """Resolve a domain name or hostname to IPv4 and IPv6 addresses."""
    try:
        cleaned = validate_host_syntax(name)
        addresses_resolved = await _resolve_allowed(cleaned, settings)
    except Exception as exc:
        audit_log("dns_lookup", {"name": name}, "rejected", str(exc))
        raise

    ipv4: list[str] = []
    ipv6: list[str] = []
    for ip_obj in addresses_resolved:
        raw_ip = str(ip_obj)
        target_list = ipv4 if ip_obj.version == 4 else ipv6
        if raw_ip not in target_list:
            target_list.append(raw_ip)

    addresses = sorted(ipv4) + sorted(ipv6)
    audit_log("dns_lookup", {"name": cleaned}, "ok", f"count={len(addresses)}")
    return {
        "name": cleaned,
        "addresses": addresses,
        "ipv4": sorted(ipv4),
        "ipv6": sorted(ipv6),
    }


async def check_port_impl(
    host: str,
    port: int,
    timeout_sec: float | None,
    settings: Settings,
) -> dict[str, Any]:
    """Check whether a TCP port on an allowed host is open or closed/filtered."""
    try:
        valid_port = validate_port(port)
        if timeout_sec is not None and (
            isinstance(timeout_sec, bool) or not isinstance(timeout_sec, (int, float))
            or not math.isfinite(timeout_sec) or not 0.5 <= timeout_sec <= 5.0
        ):
            raise ValueError("timeout_sec phải là số hữu hạn từ 0.5 đến 5.0 giây.")
        ip = _preferred_ip(await _resolve_allowed(host, settings))
    except Exception as exc:
        audit_log("check_port", {"host": host, "port": port}, "rejected", str(exc))
        raise

    effective_timeout = (
        settings.port_check_timeout_sec
        if timeout_sec is None
        else float(timeout_sec)
    )

    started = time.perf_counter()
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(ip, valid_port),
            timeout=effective_timeout,
        )
        rtt_ms = round((time.perf_counter() - started) * 1000, 2)
        writer.close()
        await writer.wait_closed()
        status = "open"
    except ConnectionRefusedError:
        rtt_ms = round((time.perf_counter() - started) * 1000, 2)
        status = "closed"
    except asyncio.TimeoutError:
        rtt_ms = round((time.perf_counter() - started) * 1000, 2)
        status = "timeout"
    except OSError:
        rtt_ms = round((time.perf_counter() - started) * 1000, 2)
        status = "unreachable"

    audit_log(
        "check_port",
        {"host": host, "ip": ip, "port": valid_port},
        "ok",
        f"status={status}",
    )
    return {
        "host": host,
        "resolved_ip": ip,
        "port": valid_port,
        "status": status,
        "rtt_ms": rtt_ms,
    }


async def read_log_impl(log_id: str, max_lines: int, settings: Settings) -> dict[str, Any]:
    """Read a bounded allowlisted operational log file with path-traversal and secret protection."""
    try:
        safe_id = validate_log_id(log_id)
        if isinstance(max_lines, bool) or not isinstance(max_lines, int) or not 1 <= max_lines <= settings.max_log_lines:
            raise ValueError(f"max_lines phải là số nguyên từ 1 đến {settings.max_log_lines}.")
        log_dir = settings.log_dir.resolve()
        candidate = log_dir / f"{safe_id}.log"
        if candidate.is_symlink():
            raise ValueError("Không cho phép đọc liên kết tượng trưng (symlink).")
        resolved = candidate.resolve()
        if resolved.parent != log_dir or not resolved.is_file():
            raise ValueError(f"Không tìm thấy nhật ký vận hành hợp lệ cho log_id={safe_id!r}.")
    except Exception as exc:
        audit_log("read_log", {"log_id": log_id, "max_lines": max_lines}, "rejected", str(exc))
        raise

    def _read_bounded() -> tuple[bytes, bool]:
        with resolved.open("rb") as fh:
            raw = fh.read(settings.max_log_bytes + 1)
        return raw[:settings.max_log_bytes], len(raw) > settings.max_log_bytes

    raw_bytes, byte_truncated = await asyncio.to_thread(_read_bounded)
    all_lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    line_truncated = len(all_lines) > max_lines
    lines = [redact_sensitive_text(line) for line in all_lines[:max_lines]]
    audit_log("read_log", {"log_id": safe_id, "max_lines": max_lines}, "ok", f"lines={len(lines)}")
    return {
        "log_id": safe_id,
        "file": resolved.name,
        "lines": lines,
        "line_count": len(lines),
        "truncated": byte_truncated or line_truncated,
    }
