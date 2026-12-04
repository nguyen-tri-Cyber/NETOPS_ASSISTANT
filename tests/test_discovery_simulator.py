"""Actual isolated UDP SNMP and loopback ICMP; never seeds production inventory."""
import asyncio
from sqlalchemy import select
from services.monitoring.models import DiscoveryScope,DiscoveryJob,SnmpProfile,InventoryAsset
from services.monitoring.discovery_worker import claim_discovery,run_discovery
from services.monitoring.snmp_collector import collect,discovery_tables
from services.monitoring.discovery_service import locate
from tests.test_snmp_simulator import simulator
from tests.test_snmp_service import inventory


def test_real_snmp_arp_fdb_icmp_worker_inventory_pipeline(simulator,monkeypatch):
    cfg,process=simulator
    extra={
        '1.3.6.1.2.1.4.22.1.2.1.127.0.0.2':'4x|001122334455',
        '1.3.6.1.2.1.4.22.1.4.1.127.0.0.2':'2|3',
        '1.3.6.1.2.1.2.2.1.6.1':'4x|00aabbccddee',
        '1.3.6.1.2.1.4.20.1.2.127.0.0.1':'2|1',
        '1.3.6.1.2.1.4.35.1.4.1.1.4.127.0.0.2':'4x|001122334455',
        '1.3.6.1.2.1.4.35.1.6.1.1.4.127.0.0.2':'2|3',
        '1.3.6.1.2.1.4.35.1.7.1.1.4.127.0.0.2':'2|1',
    }
    lines=cfg.recording_path.read_text().splitlines()+[oid+'|'+v for oid,v in extra.items()]
    cfg.recording_path.write_text('\n'.join(sorted(lines,key=lambda s:tuple(map(int,s.split('|')[0].split('.')))))+'\n')
    api,sessions,did=inventory(monkeypatch)
    monkeypatch.setenv('ALLOWED_NETWORKS','127.0.0.0/29')
    data=asyncio.run(collect('127.0.0.1',cfg,discovery=True))
    assert {r['table'] for r in data['neighbors']}=={'ipNetToMedia','ipNetToPhysical'}
    assert data['neighbors'][0]['mac']=='00:11:22:33:44:55'
    assert data['local_addresses'][0]['mac']=='00:aa:bb:cc:dd:ee'
    with sessions() as db:
        db.add(SnmpProfile(device_id=did,secret_ref='v2',version='2c',port=cfg.port))
        scope=DiscoveryScope(name='UDP loopback lab',cidr='127.0.0.0/29',settings={
            'switch_ids':[did],'concurrency':2,'timeout_seconds':.3,'reverse_dns':False,'network_context':'test_network'})
        db.add(scope);db.commit();sid=scope.id
    claim=claim_discovery(sessions)
    asyncio.run(run_discovery(sessions,claim))
    with sessions() as db:
        job=db.get(DiscoveryJob,claim[0])
        assert job.status=='completed',job.summary
        assert job.summary['addresses_probed']==6
        asset=db.scalar(select(InventoryAsset).where(InventoryAsset.mac=='00:11:22:33:44:55'))
        assert asset.latest['ip']=='127.0.0.2'
        assert asset.latest['location']['candidates']==[{'switch_id':did,'if_index':1,'vlans':[20]}]
        assert asset.latest['location']['status']=='candidate'
        assert asset.monitoring_device_id is None
        scope=db.get(DiscoveryScope,sid)
        scope.settings={**scope.settings,'uplinks':{str(did):[1]}};scope.next_run_at=None;db.commit()
    second=claim_discovery(sessions)
    asyncio.run(run_discovery(sessions,second))
    with sessions() as db:
        asset=db.scalar(select(InventoryAsset).where(InventoryAsset.mac=='00:11:22:33:44:55'))
        assert asset.latest['location']['status']=='unknown'
        assert asset.latest['location']['excluded_uplinks'][0]['if_index']==1
    process.terminate();process.wait(timeout=5)
    with sessions() as db:
        db.get(DiscoveryScope,sid).next_run_at=None;db.commit()
    third=claim_discovery(sessions)
    asyncio.run(run_discovery(sessions,third))
    with sessions() as db:
        assert db.get(DiscoveryJob,third[0]).status=='partial'
        assert db.scalar(select(InventoryAsset).where(InventoryAsset.mac=='00:11:22:33:44:55')) is not None


def test_lldp_local_port_is_mapped_by_identifier_not_numeric_index():
    class Reader:
        async def walk(self,oid,**kwargs):
            return {
                '1.0.8802.1.1.2.1.4.1.1.4':{'0.7.1':4,'0.8.1':4},
                '1.0.8802.1.1.2.1.4.1.1.12':{'0.7.1':'20:00','0.8.1':'08:00'},
                '1.0.8802.1.1.2.1.3.7.1.3':{'7':'Gi24','8':'unmapped'},
                '1.0.8802.1.1.2.1.3.7.1.2':{'7':5,'8':7},
            }.get(oid,{})
    result=asyncio.run(discovery_tables(Reader(),[{'if_index':1024,'name':'Gi24'}]))
    assert result['lldp_uplinks']==[1024]
    assert result['lldp_unresolved_local_ports']==['8']
