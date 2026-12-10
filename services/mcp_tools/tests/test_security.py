"""Security and input validation unit tests."""

import pytest

from services.mcp_tools.config import parse_allowed_networks
from services.mcp_tools.security import (
    resolve_and_validate_host,
    validate_host_syntax,
    validate_port,
)


@pytest.mark.parametrize(
    "bad_host",
    [
        "",
        "   ",
        "127.0.0.1; whoami",
        "127.0.0.1 && dir",
        "127.0.0.1 | cat /etc/passwd",
        "$(whoami).local",
        "`id`",
        "host name",
        "127.0.0.1\nid",
    ],
)
def test_validate_host_syntax_rejects_injection(bad_host: str) -> None:
    with pytest.raises(ValueError):
        validate_host_syntax(bad_host)


@pytest.mark.parametrize("good_host", ["127.0.0.1", "192.168.1.10", "localhost", "lms.uth.edu.vn"])
def test_validate_host_syntax_accepts_valid(good_host: str) -> None:
    assert validate_host_syntax(good_host) == good_host


def test_resolve_and_validate_host_blocks_external_and_metadata_ips() -> None:
    nets = parse_allowed_networks("127.0.0.0/8,192.168.0.0/16")
    assert resolve_and_validate_host("127.0.0.1", nets) == "127.0.0.1"
    assert resolve_and_validate_host("192.168.1.5", nets) == "192.168.1.5"

    for blocked in ("8.8.8.8", "1.1.1.1"):
        with pytest.raises(ValueError, match="ngoài dải mạng được phép"):
            resolve_and_validate_host(blocked, nets)

    metadata_network = parse_allowed_networks("169.254.169.254/32")
    with pytest.raises(ValueError, match="Link-local address"):
        resolve_and_validate_host("169.254.169.254", metadata_network)


@pytest.mark.parametrize("bad_port", [0, -1, 65536, 99999, True, "80"])
def test_validate_port_rejects_invalid(bad_port: object) -> None:
    with pytest.raises(ValueError):
        validate_port(bad_port)  # type: ignore[arg-type]


def test_validate_port_accepts_valid() -> None:
    assert validate_port(80) == 80
    assert validate_port(443) == 443
    assert validate_port(65535) == 65535
