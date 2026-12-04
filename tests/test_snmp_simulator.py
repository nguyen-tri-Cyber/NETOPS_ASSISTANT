"""Real UDP collector checks against an isolated, short-lived SNMP Simulator.

No production database, inventory, secrets or running services are used.
"""
import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
from services.monitoring.snmp_collector import collect, SnmpError, IF, IFX


def recording():
    rows={
        '1.3.6.1.2.1.1.1.0':(4,'Isolated test switch'),
        '1.3.6.1.2.1.1.2.0':(6,'1.3.6.1.4.1.8072'),
        '1.3.6.1.2.1.1.3.0':(67,'100000'),
        '1.3.6.1.2.1.1.5.0':(4,'test-switch'),
        IF+'.2.1':(4,'GigabitEthernet1'),IF+'.5.1':(66,'1000000000'),
        IF+'.7.1':(2,'1'),IF+'.8.1':(2,'1'),
        IF+'.10.1':(65,'1000'),IF+'.16.1':(65,'2000'),
        IF+'.13.1':(65,'2'),IF+'.14.1':(65,'3'),
        IF+'.19.1':(65,'4'),IF+'.20.1':(65,'5'),
        IFX+'.1.1':(4,'Gi1'),IFX+'.6.1':(70,'4294969000'),
        IFX+'.10.1':(70,'4294969500'),IFX+'.15.1':(66,'1000'),
        IFX+'.18.1':(4,'uplink-test'),IFX+'.19.1':(67,'0'),
        '1.3.6.1.2.1.17.1.4.1.2.7':(2,'1'),
        '1.3.6.1.2.1.17.7.1.2.2.1.2.10.0.17.34.51.68.85':(2,'7'),
        '1.3.6.1.2.1.17.7.1.2.2.1.3.10.0.17.34.51.68.85':(2,'3'),
        '1.3.6.1.2.1.17.7.1.4.2.1.3.0.20':(66,'10'),
        '1.3.6.1.2.1.25.3.3.1.2.1':(2,'13'),
        '1.3.6.1.2.1.25.2.3.1.2.1':(6,'1.3.6.1.2.1.25.2.1.2'),
        '1.3.6.1.2.1.25.2.3.1.4.1':(2,'1024'),
        '1.3.6.1.2.1.25.2.3.1.5.1':(2,'1000'),
        '1.3.6.1.2.1.25.2.3.1.6.1':(2,'250'),
        '1.3.6.1.2.1.47.1.1.1.1.5.1':(2,'3'),
        '1.3.6.1.2.1.47.1.1.1.1.13.1':(4,'test-model'),
        '1.3.6.1.2.1.99.1.1.1.1.1':(2,'8'),
        '1.3.6.1.2.1.99.1.1.1.2.1':(2,'8'),
        '1.3.6.1.2.1.99.1.1.1.3.1':(2,'0'),
        '1.3.6.1.2.1.99.1.1.1.4.1':(2,'42500'),
        '1.3.6.1.2.1.99.1.1.1.5.1':(2,'1'),
    }
    return '\n'.join(f'{oid}|{tag}|{value}' for oid,(tag,value) in sorted(rows.items(),key=lambda r:tuple(map(int,r[0].split('.')))))+'\n'


@pytest.fixture
def simulator(tmp_path, monkeypatch):
    data=tmp_path/'recordings';data.mkdir()
    (data/'lab.snmprec').write_text(recording(),encoding='utf-8')
    secrets=tmp_path/'secrets';secrets.mkdir()
    (secrets/'v2.json').write_text(json.dumps({'community':'lab'}))
    (secrets/'v3.json').write_text(json.dumps({'username':'test-user','auth_key':'test-auth-123','priv_key':'test-priv-123'}))
    (secrets/'bad.json').write_text(json.dumps({'community':'incorrect'}))
    (secrets/'bad3.json').write_text(json.dumps({'username':'test-user','auth_key':'incorrect-auth','priv_key':'incorrect-priv'}))
    monkeypatch.setenv('SNMP_SECRET_DIR',str(secrets))
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.1/32')
    ports=[]
    for _ in range(3):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind(('127.0.0.1',0));ports.append(sock.getsockname()[1])
    port=ports[0]
    log=(tmp_path/'simulator.log').open('w',encoding='utf-8')
    process=subprocess.Popen([sys.executable,'-m','snmpsim.commands.responder',
        '--data-dir',str(data),'--cache-dir',str(tmp_path/'cache'),
        *[arg for port in ports for arg in ('--agent-udpv4-endpoint',f'127.0.0.1:{port}')],
        '--v3-user','test-user','--v3-auth-key','test-auth-123','--v3-auth-proto','SHA256',
        '--v3-priv-key','test-priv-123','--v3-priv-proto','AES128'],stdout=log,stderr=log)
    cfg=SimpleNamespace(version='2c',secret_ref='v2',port=port,timeout_seconds=1,
        deadline_seconds=15,max_rows=64,context_name='',test_ports=ports,recording_path=data/'lab.snmprec')
    try:
        async def ready():
            deadline=time.monotonic()+12
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    log.flush()
                    raise AssertionError((tmp_path/'simulator.log').read_text())
                try:
                    await collect('127.0.0.1',cfg,system_only=True)
                    return
                except SnmpError:
                    await asyncio.sleep(.1)
            log.flush()
            raise AssertionError('Simulator not ready: '+(tmp_path/'simulator.log').read_text())
        asyncio.run(ready())
        yield cfg, process
    finally:
        process.terminate()
        process.wait(timeout=5)
        log.close()


@pytest.mark.parametrize('version,reference,context',[('2c','v2',''),('3','v3','lab')])
def test_real_udp_full_collection_v2c_and_v3_authpriv(simulator,version,reference,context):
    cfg,_=simulator
    cfg.version,cfg.secret_ref,cfg.context_name=version,reference,context
    data=asyncio.run(collect('127.0.0.1',cfg))
    assert data['system']['name']=='test-switch'
    assert data['system']['model']=='test-model'
    assert data['interfaces'][0]['speed_bps']==1_000_000_000
    assert data['interfaces'][0]['in_octets64']==4294969000
    assert data['interfaces'][0]['in_errors']==3
    assert data['macs']==[{'mac':'00:11:22:33:44:55','bridge_port':7,'if_index':1,'fdb_id':10,'vlans':[20]}]
    assert data['cpu_percent']==13
    assert data['memory'][0]['used']==250
    assert data['temperatures']==[{'sensor_index':'1','celsius':42.5}]
    assert 'test-auth' not in str(data) and 'test-priv' not in str(data)


def test_real_udp_wrong_credentials_and_out_of_scope(simulator):
    cfg,_=simulator
    cfg.secret_ref='bad'
    with pytest.raises(SnmpError):
        asyncio.run(collect('127.0.0.1',cfg,system_only=True))
    with pytest.raises(SnmpError,match='TARGET_OR_SECRET_INVALID'):
        asyncio.run(collect('192.0.2.1',cfg,system_only=True))
    cfg.version,cfg.secret_ref,cfg.context_name='3','bad3','lab'
    with pytest.raises(SnmpError):
        asyncio.run(collect('127.0.0.1',cfg,system_only=True))


def test_real_udp_multiple_switches_concurrently_and_offline_timeout(simulator):
    cfg,proc=simulator
    async def many():
        return await asyncio.gather(*(collect('127.0.0.1',SimpleNamespace(**{**vars(cfg),'port':port})) for port in cfg.test_ports))
    assert len(asyncio.run(many()))==3
    proc.terminate();proc.wait(timeout=5)
    with pytest.raises(SnmpError):
        asyncio.run(collect('127.0.0.1',cfg,system_only=True))


def test_real_udp_port_change_and_worker_database_pipeline(simulator,monkeypatch):
    from tests.test_snmp_service import inventory
    from services.monitoring.models import SnmpProfile
    from services.monitoring.snmp_service import claim_snmp_due,poll_snmp
    cfg,_=simulator
    api,sessions,did=inventory(monkeypatch)
    with sessions() as db:
        db.add(SnmpProfile(device_id=did,secret_ref='v2',version='2c',port=cfg.port))
        db.commit()
    asyncio.run(poll_snmp(sessions,claim_snmp_due(sessions,1)[0]))
    first=api.get(f'/api/v2/devices/{did}/snmp',headers={'Authorization':'Bearer test-secret'}).json()
    assert first['snapshots'][0]['data']['interfaces'][0]['oper_status']==1
    contents=cfg.recording_path.read_text()
    cfg.recording_path.write_text(contents.replace(IF+'.8.1|2|1',IF+'.8.1|2|2')
        .replace('4294969000','4294970000'))
    with sessions() as db:
        db.get(SnmpProfile,did).next_poll_at=None
        db.commit()
    asyncio.run(poll_snmp(sessions,claim_snmp_due(sessions,1)[0]))
    second=api.get(f'/api/v2/devices/{did}/snmp',headers={'Authorization':'Bearer test-secret'}).json()
    port=second['snapshots'][0]['data']['interfaces'][0]
    assert port['oper_status']==2
    assert port['in_octets64']==4294970000
    assert 0 < port['in_bps'] < 1_000_000_000
    assert first['snapshots'][0]['data']['interfaces'][0]['in_bps'] is None
