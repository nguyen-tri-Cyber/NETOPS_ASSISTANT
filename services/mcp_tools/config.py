"""Configuration loader for NetOps MCP Server.

Reads settings from environment variables with safe production defaults.
"""

from __future__ import annotations

import ipaddress
import math
import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ALLOWED_NETWORKS = (
    "127.0.0.1/32",
    "::1/128",
)
DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "data" / "device-logs"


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
    log_dir: Path = field(default=DEFAULT_LOG_DIR)
    max_log_bytes: int = 4096
    max_log_lines: int = 50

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
        if not isinstance(self.max_log_bytes, int) or isinstance(self.max_log_bytes, bool) or not 128 <= self.max_log_bytes <= 65536:
            raise ValueError("max_log_bytes phải nằm trong [128, 65536].")
        if not isinstance(self.max_log_lines, int) or isinstance(self.max_log_lines, bool) or not 1 <= self.max_log_lines <= 200:
            raise ValueError("max_log_lines phải nằm trong [1, 200].")

    @classmethod
    def from_env(cls) -> Settings:
        """Load settings from environment variables."""
        raw_log_dir = os.getenv("MCP_LOG_DIR", "").strip()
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
            log_dir=Path(raw_log_dir) if raw_log_dir else DEFAULT_LOG_DIR,
            max_log_bytes=int(os.getenv("MCP_MAX_LOG_BYTES", "4096")),
            max_log_lines=int(os.getenv("MCP_MAX_LOG_LINES", "50")),
        )
