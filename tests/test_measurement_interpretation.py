import asyncio
import json
import subprocess
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from services.mcp_tools.config import Settings
from services.mcp_tools.tools import ping_host_impl
from services.monitoring.ai_data import execute_query, render_query
from services.monitoring.db import Base
from services.monitoring.models import Device, CheckResult
from shared.contracts import ToolResult
from shared.data_access import DataQuery


@pytest.mark.parametrize('system,output,sent,replies,percent', [
    ('Linux', '64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=1.25 ms\n64 bytes from 127.0.0.1: icmp_seq=3 ttl=64 time=2.75 ms\n4 packets transmitted, 2 received, 50% packet loss, time 3001ms', 4, 2, 50.0),
    ('Windows', 'Reply from 127.0.0.1: bytes=32 time<1ms TTL=128\nReply from 127.0.0.1: bytes=32 time=2ms TTL=128\nPackets: Sent = 4, Received = 2, Lost = 2 (50% loss)', 4, 2, 50.0),
    ('Windows', 'Reply from 127.0.0.1: Destination host unreachable.\nPackets: Sent = 4, Received = 4, Lost = 0 (0% loss)', 4, 0, 100.0),
    ('Linux', '4 packets transmitted, 0 received, 100% packet loss, time 3001ms', 4, 0, 100.0),
    ('Linux', '64 bytes from 127.0.0.1: icmp_seq=1 ttl=64 time=1.25 ms', None, None, None),
])
def test_ping_statistics_use_observed_echo_replies_not_requested_count(system, output, sent, replies, percent):
    proc = subprocess.CompletedProcess(['ping'], 0, output, '')
    with patch('services.mcp_tools.tools.platform.system', return_value=system), patch(
        'services.mcp_tools.tools._run_ping_subprocess', return_value=proc
    ):
        result = asyncio.run(ping_host_impl('127.0.0.1', 4, Settings.from_env()))
    assert result['packets_sent'] == sent
    assert result['echo_replies'] == replies
    assert result['icmp_no_reply_percent'] == percent
    assert result['sample_complete'] is (sent is not None)


def test_interrupted_ping_does_not_invent_packet_counts_or_loss():
    with patch('services.mcp_tools.tools._run_ping_subprocess', side_effect=subprocess.TimeoutExpired('ping', 1)):
        result = asyncio.run(ping_host_impl('127.0.0.1', 4, Settings.from_env()))
    assert result['sample_complete'] is False
    assert result['packets_sent'] is None and result['icmp_no_reply_percent'] is None


def test_packet_evidence_survives_redaction_and_grounding_without_becoming_tcp_loss():
    from services.agent.product import safe_tool_result
    from services.agent.grounding import build_grounding, render_grounded_answer
    raw = ToolResult(name='ping_host', ok=True, simulated=False, data={
        'reachable':True,'rtt_ms':54.0,'packets_sent':4,'echo_replies':2,
        'icmp_no_reply_percent':50.0,'sample_complete':True,'host':'private.example',
    })
    safe = safe_tool_result(raw)
    assert safe.data['rtt_ms'] == 54.0 and safe.data['echo_replies'] == 2
    assert 'private.example' not in safe.model_dump_json()
    grounding = build_grounding({}, [safe])
    answer = render_grounded_answer('{"observations":[],"next_steps":[]}', grounding)
    assert '2/4' in answer and 'RTT' in answer and 'ICMP' in answer
    assert 'không' in answer and 'HTTPS' in answer


def seeded_session():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    return Session(engine)


def test_success_only_statistics_still_report_timeout_population_and_window():
    with seeded_session() as session:
        d=Device(name='Web',host='web.example',service_type='https')
        session.add(d);session.flush()
        start=datetime(2026,12,4,14,tzinfo=timezone.utc)
        session.add_all([
            CheckResult(device_id=d.id,checked_at=start,ok=True,latency_ms=100),
            CheckResult(device_id=d.id,checked_at=start+timedelta(minutes=1),ok=False,error_code='TIMEOUT'),
            CheckResult(device_id=d.id,checked_at=start+timedelta(minutes=2),ok=True,latency_ms=300),
        ]);session.commit()
        result=execute_query(session,DataQuery(resource='checks',device_id=d.id,ok=True,aggregate='stats'), 'admin')
        assert result['stats']['average']==200 and result['stats']['samples']==2
        context=result['measurement_context']
        assert context['total_checks']==3 and context['timeout_checks']==1
        assert context['outcome_filter']=={'ok':True}
        assert context['first_at'].startswith('2026-12-04T14:00')
        assert context['last_at'].startswith('2026-12-04T14:02')
        text=render_query(result)
        assert 'HTTPS' in text and 'RTT' in text and 'timeout' in text.lower()


def test_statistics_cannot_mix_ping_and_https():
    with seeded_session() as session:
        for service in ('icmp','https'):
            d=Device(name=service,host='127.0.0.1',service_type=service)
            session.add(d);session.flush()
            session.add(CheckResult(device_id=d.id,ok=True,latency_ms=10))
        session.commit()
        with pytest.raises(HTTPException) as error:
            execute_query(session,DataQuery(resource='checks',aggregate='stats'),'admin')
        assert error.value.status_code==422


def test_icmp_sample_is_persisted_and_exported_with_protocol_meaning(monkeypatch):
    from types import SimpleNamespace
    from services.monitoring.probe import probe
    from services.monitoring.repository import save_check
    from services.monitoring.evidence import device_evidence
    async def fake_ping(*args, **kwargs):
        return {'reachable':True,'rtt_ms':2.0,'packets_sent':4,'echo_replies':2,
                'icmp_no_reply_percent':50.0,'sample_complete':True}
    monkeypatch.setattr('services.monitoring.probe.ping_host_impl',fake_ping)
    result=asyncio.run(probe(SimpleNamespace(host='127.0.0.1',service_type='icmp',
        authorized=True,enabled=True,timeout_seconds=5)))
    with seeded_session() as session:
        device=Device(name='Router',host='127.0.0.1',service_type='icmp',enabled=True,
                      authorized=True,interval_seconds=60)
        session.add(device);session.flush()
        save_check(session,device,result)
        evidence=device_evidence(session,device.id)
        assert evidence['checks'][0]['echo_replies']==2
        assert evidence['checks'][0]['packets_sent']==4
        assert evidence['checks'][0]['icmp_no_reply_percent']==50.0
        assert evidence['measurement']['label']=='RTT ping'
        assert evidence['sample']['returned_checks']==1


def test_admin_mcp_retains_population_context_with_success_filter():
    from services.monitoring.admin_mcp import query_admin, result
    with seeded_session() as session:
        device=Device(name='Web',host='web.example',service_type='https')
        session.add(device);session.flush()
        session.add_all([CheckResult(device_id=device.id,ok=True,latency_ms=100),
                         CheckResult(device_id=device.id,ok=False,error_code='TIMEOUT')])
        session.commit()
        exported=result(query_admin(session,DataQuery(resource='checks',device_id=device.id,ok=True,aggregate='stats'))).structured_content
        assert exported['measurement_context']['timeout_checks']==1
        assert exported['measurement_context']['total_checks']==2
        assert exported['stats']['samples']==1
