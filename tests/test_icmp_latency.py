import asyncio
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from services.mcp_tools.config import Settings
from services.mcp_tools.tools import ping_host_impl
from services.monitoring.db import Base
from services.monitoring.models import Device, Metric
from services.monitoring.probe import probe
from services.monitoring.repository import save_check


@pytest.mark.parametrize('system,output,reachable,rtt', [
    ('Windows', 'Reply from 127.0.0.1: bytes=32 time<1ms TTL=128', True, 1.0),
    ('Windows', 'Reply from 127.0.0.1: bytes=32 time=12ms TTL=128\nReply from 127.0.0.1: bytes=32 time=16ms TTL=128', True, 14.0),
    ('Windows', 'Reply from ::1: time=2ms', True, 2.0),
    ('Linux', '64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=0.031 ms', True, 0.031),
    ('Linux', '64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=1,25 ms', True, 1.25),
    ('Linux', 'unrecognized output', True, None),
    ('Windows', 'Reply from 127.0.0.1: Destination host unreachable.', False, None),
])
def test_ping_reports_reply_rtt(system, output, reachable, rtt):
    ip = '::1' if '::1' in output else '127.0.0.1'
    proc = subprocess.CompletedProcess(['ping'], 0, output, '')
    with patch('services.mcp_tools.tools.platform.system', return_value=system), patch(
        'services.mcp_tools.tools._run_ping_subprocess', return_value=proc
    ):
        result = asyncio.run(ping_host_impl(ip, 1, Settings.from_env()))
    assert result['reachable'] is reachable
    assert result['rtt_ms'] == rtt


def test_ping_timeout_has_no_rtt():
    with patch('services.mcp_tools.tools._run_ping_subprocess', side_effect=subprocess.TimeoutExpired('ping', 1)):
        result = asyncio.run(ping_host_impl('127.0.0.1', 1, Settings.from_env()))
    assert result['rtt_ms'] is None


@pytest.mark.parametrize('reachable,rtt', [(True, 2.5), (True, None), (False, None)])
def test_icmp_uses_rtt_and_persists_separate_duration(reachable, rtt):
    device = SimpleNamespace(authorized=True, enabled=True, host='127.0.0.1',
                             service_type='icmp', timeout_seconds=3)
    async def fake_ping(*args, **kwargs):
        return {'reachable': reachable, 'rtt_ms': rtt}
    with patch('services.monitoring.probe.ping_host_impl', fake_ping), patch(
        'services.monitoring.probe.time.perf_counter', side_effect=[10.0, 10.25]
    ):
        result = asyncio.run(probe(device))
    assert result.ok is reachable
    assert result.latency_ms == rtt
    assert result.check_duration_ms == 250.0

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        row = Device(name='RTT test', host=device.host, service_type='icmp',
                     interval_seconds=60, authorized=True, enabled=True)
        session.add(row)
        session.flush()
        check = save_check(session, row, result)
        assert check.latency_ms == rtt
        metrics = {m.name: m.value for m in session.scalars(select(Metric))}
        assert metrics['check_duration'] == 250.0
        assert metrics.get('latency') == rtt
