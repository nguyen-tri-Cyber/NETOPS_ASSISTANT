"""Configuration loader for NetOps MCP Server.

Reads settings from environment variables with safe defaults for lab environments.
"""

from __future__ import annotations

import ipaddress
import math
import os
from dataclasses import dataclass

DEFAULT_ALLOWED_NETWORKS = (
    "127.0.0.1/32",
    "::1/128",
)


def parse_allowed_networks(raw: str | None) -> tuple[ipaddress._BaseNetwork, ...]:
    """Parse a comma-separated CIDR list into ipaddress network objects."""
    items = (
        [part.strip() for part in raw.split(",") if part.strip()]
        if raw is not None
        else list(DEFAULT_ALLOWED_NETWORKS)
    )
    if not items:
        raise ValueError("ALLOWED_NETWORKS must contain at least one CIDR range.")
    return tuple(ipaddress.ip_network(cidr, strict=False) for cidr in items)


@dataclass(frozen=True)
class Settings:
    """Immutable runtime configuration for the MCP server."""

    transport: str
    host: str
    port: int
    streamable_http_path: str
    allowed_networks: tuple[ipaddress._BaseNetwork, ...]
    ping_timeout_sec: float
    port_check_timeout_sec: float
    dns_timeout_sec: float
    log_level: str

    def __post_init__(self) -> None:
        if self.transport not in {"streamable-http", "stdio"}:
            raise ValueError("MCP_TRANSPORT phải là streamable-http hoặc stdio.")
        if isinstance(self.port, bool) or not isinstance(self.port, int) or not 1 <= self.port <= 65535:
            raise ValueError("MCP_PORT phải nằm trong 1..65535.")
        if not self.host or any(c.isspace() for c in self.host):
            raise ValueError("MCP_HOST không hợp lệ.")
        if not self.streamable_http_path.startswith("/") or any(
            c.isspace() or c in "?#" for c in self.streamable_http_path
        ):
            raise ValueError("MCP_HTTP_PATH phải là đường dẫn bắt đầu bằng /.")
        if not self.allowed_networks:
            raise ValueError("ALLOWED_NETWORKS không được để trống.")
        for name, maximum in (("ping_timeout_sec", 30), ("dns_timeout_sec", 10),
                              ("port_check_timeout_sec", 5)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 < value <= maximum:
                raise ValueError(f"{name} phải là số hữu hạn trong (0, {maximum}].")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("LOG_LEVEL không hợp lệ.")

    @classmethod
    def from_env(cls) -> Settings:
        """Load settings from environment variables."""
        return cls(
            transport=os.getenv("MCP_TRANSPORT", "streamable-http").strip().lower(),
            host=os.getenv("MCP_HOST", "127.0.0.1").strip(),
            port=int(os.getenv("MCP_PORT", "8002")),
            streamable_http_path=os.getenv("MCP_HTTP_PATH", "/mcp").strip() or "/mcp",
            allowed_networks=parse_allowed_networks(os.getenv("ALLOWED_NETWORKS")),
            ping_timeout_sec=float(os.getenv("PING_TIMEOUT_SEC", "10")),
            port_check_timeout_sec=float(os.getenv("PORT_CHECK_TIMEOUT_SEC", "2.0")),
            dns_timeout_sec=float(os.getenv("DNS_TIMEOUT_SEC", "3.0")),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )
