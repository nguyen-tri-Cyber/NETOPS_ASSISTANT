import asyncio
import ipaddress
from types import SimpleNamespace

from services.mcp_tools.config import Settings
from services.monitoring import probe as probes


def test_icmp_uses_device_timeout_without_changing_global_settings(monkeypatch):
    cfg = Settings.from_env()
    monkeypatch.setattr(probes, 'resolve_host_addresses', lambda host: [ipaddress.ip_address('127.0.0.1')])
    observed = []

    async def ping(host, count, settings):
        observed.append(settings.ping_timeout_sec)
        return {'reachable': False}

    monkeypatch.setattr(probes, 'ping_host_impl', ping)
    device = SimpleNamespace(host='127.0.0.1', service_type='icmp', authorized=True,
                             enabled=True, timeout_seconds=0.5)
    result = asyncio.run(probes.probe(device, cfg))
    assert not result.ok
    assert observed == [0.5]
    assert cfg.ping_timeout_sec > 0.5
