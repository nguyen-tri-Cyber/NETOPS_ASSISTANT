"""Input validation, network allowlist enforcement, and structured audit logging."""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import sys
from datetime import datetime, timezone
from typing import Any

# Strict RFC-1123 hostname pattern (no spaces, no shell metacharacters)
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)*"
    r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.?$"
)
_DANGEROUS_CHARS = set(";&|`$()<>\n\r\t\x00'\"\\ %")


def configure_audit_logger(level: str = "INFO") -> logging.Logger:
    """Configure structured logging to stderr (never stdout, preserving stdio JSON-RPC)."""
    logger = logging.getLogger("netops_mcp.audit")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    return logger


_audit_logger = configure_audit_logger()


def audit_log(tool: str, params: dict[str, Any], status: str, detail: str = "") -> None:
    """Emit a structured JSON audit record to stderr."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "tool": tool,
        "params": params,
        "status": status,
        "detail": detail,
    }
    _audit_logger.info(json.dumps(entry, ensure_ascii=False))


def validate_host_syntax(host: str) -> str:
    """Validate that host is a clean IP literal or RFC-1123 hostname without injection chars."""
    if not isinstance(host, str):
        raise ValueError("Host phải là chuỗi ký tự.")
    cleaned = host.strip()
    if not cleaned:
        raise ValueError("Host không được để trống.")
    if any(ch in _DANGEROUS_CHARS for ch in cleaned):
        raise ValueError(f"Host chứa ký tự không hợp lệ hoặc có dấu hiệu chèn lệnh: {cleaned!r}")

    try:
        ipaddress.ip_address(cleaned)
        return cleaned
    except ValueError:
        pass

    if not _HOSTNAME_RE.match(cleaned):
        raise ValueError(f"Tên miền hoặc địa chỉ host không hợp lệ: {cleaned!r}")
    return cleaned


def resolve_host_addresses(host: str) -> list[ipaddress._BaseAddress]:
    """Resolve once. Call from a worker thread when used by an async tool."""
    cleaned = validate_host_syntax(host)

    try:
        ip_obj = ipaddress.ip_address(cleaned)
        resolved_ips = [ip_obj]
    except ValueError:
        try:
            addr_info = socket.getaddrinfo(cleaned, None, proto=socket.IPPROTO_TCP)
        except socket.gaierror:
            addr_info = socket.getaddrinfo(cleaned, None)

        seen: list[ipaddress._BaseAddress] = []
        for item in addr_info:
            raw_ip = item[4][0].split("%")[0]
            ip_obj = ipaddress.ip_address(raw_ip)
            if ip_obj not in seen:
                seen.append(ip_obj)
        if not seen:
            raise ValueError(f"Không phân giải được địa chỉ IP cho {cleaned!r}.")
        resolved_ips = seen

    return resolved_ips


def validate_address_scope(
    addresses: list[ipaddress._BaseAddress],
    allowed_networks: tuple[ipaddress._BaseNetwork, ...],
) -> None:
    """Fail closed if even one answer is outside the explicitly allowed scope."""
    for ip_obj in addresses:
        # Cloud metadata and other link-local endpoints must stay outside probe scope.
        scope_ip = getattr(ip_obj, "ipv4_mapped", None) or ip_obj
        if scope_ip.is_link_local:
            raise ValueError(f"Link-local address {ip_obj} is not allowed for probes.")
        if not any(ip_obj in net for net in allowed_networks):
            raise ValueError(
                f"Địa chỉ {ip_obj} nằm ngoài dải mạng được phép."
            )


def resolve_and_validate_host(
    host: str,
    allowed_networks: tuple[ipaddress._BaseNetwork, ...],
) -> str:
    """Synchronous helper; async tools use a bounded worker instead."""
    resolved_ips = resolve_host_addresses(host)
    validate_address_scope(resolved_ips, allowed_networks)
    ipv4 = next((ip for ip in resolved_ips if ip.version == 4), None)
    return str(ipv4 or resolved_ips[0])


def validate_port(port: int) -> int:
    """Ensure port is an integer in the valid TCP range 1..65535."""
    if isinstance(port, bool) or not isinstance(port, int):
        raise ValueError("Cổng (port) phải là số nguyên.")
    if not (1 <= port <= 65535):
        raise ValueError(f"Cổng {port} nằm ngoài phạm vi hợp lệ (1-65535).")
    return port


_LOG_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_LOG_SECRET_PATTERNS = (
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bAQ\.[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bsk-(?:proj-)?[0-9A-Za-z\-_]{16,}\b"),
    re.compile(r"\b(?:ghp_[0-9A-Za-z]{20,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b((?:GEMINI|LLM|OPENAI)_API_KEY\s*[:=]\s*)([^\s'\"]+|'[^']*'|\"[^\"]*\")"),
    re.compile(r"(?i)\b(Bearer\s+)([A-Za-z0-9._\-]{12,})"),
)


def validate_log_id(log_id: str) -> str:
    """Ensure log_id is a strict identifier without traversal or path separators."""
    if not isinstance(log_id, str):
        raise ValueError("log_id phải là chuỗi ký tự.")
    cleaned = log_id.strip()
    if not _LOG_ID_RE.fullmatch(cleaned):
        raise ValueError("log_id không hợp lệ; chỉ cho phép chữ, số, '-' và '_'.")
    return cleaned


def redact_sensitive_text(text: str) -> str:
    """Mask credential/secret tokens if any accidentally appear inside log files."""
    masked = text
    for pattern in _LOG_SECRET_PATTERNS:
        if pattern.groups == 2:
            masked = pattern.sub(r"\1[REDACTED]", masked)
        else:
            masked = pattern.sub("[REDACTED]", masked)
    return masked
