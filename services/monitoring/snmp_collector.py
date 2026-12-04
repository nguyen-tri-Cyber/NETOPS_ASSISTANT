"""Bounded read-only SNMP collection. Numeric OIDs avoid runtime MIB downloads."""
import asyncio
import os
import re
from pathlib import Path

from services.mcp_tools.config import Settings
from services.mcp_tools.security import resolve_host_addresses, validate_address_scope

SYSTEM = {'description':'1.3.6.1.2.1.1.1.0', 'object_id':'1.3.6.1.2.1.1.2.0',
          'uptime_ticks':'1.3.6.1.2.1.1.3.0', 'name':'1.3.6.1.2.1.1.5.0'}
IF = '1.3.6.1.2.1.2.2.1'
IFX = '1.3.6.1.2.1.31.1.1.1'
COLUMNS = {'description':IF+'.2', 'speed_bps':IF+'.5', 'admin_status':IF+'.7',
    'oper_status':IF+'.8', 'in_octets32':IF+'.10', 'in_discards':IF+'.13',
    'in_errors':IF+'.14', 'out_octets32':IF+'.16', 'out_discards':IF+'.19',
    'out_errors':IF+'.20', 'name':IFX+'.1', 'in_octets64':IFX+'.6',
    'out_octets64':IFX+'.10', 'high_speed_mbps':IFX+'.15', 'alias':IFX+'.18',
    'discontinuity_ticks':IFX+'.19'}


class SnmpError(Exception):
    """Only controlled error codes cross the collector boundary."""


def counter_rate(previous, current, seconds, bits, speed_bps, *, discontinuity=False):
    if previous is None or current is None or seconds <= 0 or discontinuity:
        return None
    modulus = 1 << bits
    if not (0 <= previous < modulus and 0 <= current < modulus):
        return None
    # A counter can wrap more than once even if the new value exceeds the old.
    if bits == 32 and (not speed_bps or speed_bps * seconds / 8 >= modulus):
        return None
    delta = current - previous
    if delta < 0:
        if not speed_bps or previous < modulus * .9 or current > modulus * .1:
            return None
        delta += modulus
    rate = delta * 8 / seconds
    return rate if not speed_bps or rate <= speed_bps else None


def load_secret(reference):
    """A reference addresses one file in a server-controlled secret directory."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', reference):
        raise SnmpError('SECRET_UNAVAILABLE')
    try:
        import json
        root = Path(os.environ.get('SNMP_SECRET_DIR', '/run/secrets/snmp')).resolve()
        path = (root / (reference + '.json')).resolve()
        if path.parent != root:
            raise ValueError()
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (OSError, ValueError):
        raise SnmpError('SECRET_UNAVAILABLE') from None


class Reader:
    def __init__(self, engine, auth, target, context, max_rows):
        self.engine, self.auth, self.target, self.context = engine, auth, target, context
        self.max_rows = max_rows

    async def get(self, oids):
        from pysnmp.hlapi.v3arch.asyncio import get_cmd, ObjectType, ObjectIdentity
        error, status, _, values = await get_cmd(self.engine, self.auth, self.target, self.context,
            *(ObjectType(ObjectIdentity(oid)) for oid in oids), lookupMib=False)
        if error or status:
            raise SnmpError('SNMP_REQUEST_FAILED')
        return [self.value(value) for _, value in values]

    @staticmethod
    def value(value):
        from pysnmp.proto.rfc1905 import NoSuchObject, NoSuchInstance, EndOfMibView
        from pysnmp.proto.rfc1902 import Integer, Integer32, Counter32, Counter64, Gauge32, TimeTicks
        if isinstance(value, (NoSuchObject, NoSuchInstance, EndOfMibView)):
            return None
        if isinstance(value, (Integer, Integer32, Counter32, Counter64, Gauge32, TimeTicks)):
            return int(value)
        return value.prettyPrint()[:512]

    async def walk(self, root, *, physical=False):
        from pysnmp.hlapi.v3arch.asyncio import bulk_walk_cmd, ObjectType, ObjectIdentity
        result = {}
        last = tuple(map(int, root.split('.')))
        async for error, status, _, values in bulk_walk_cmd(self.engine, self.auth, self.target,
                self.context, 0, 25, ObjectType(ObjectIdentity(root)),
                lexicographicMode=False, lookupMib=False):
            if error:
                raise SnmpError('SNMP_REQUEST_FAILED')
            if status:
                raise SnmpError('SNMP_TABLE_FAILED')
            for oid, value in values:
                key = str(oid)
                if not key.startswith(root + '.'):
                    return result
                current = tuple(oid)
                if current <= last:
                    raise SnmpError('SNMP_NON_INCREASING_OID')
                last = current
                parsed = (':'.join(f'{n:02x}' for n in value.asOctets())
                          if physical and hasattr(value,'asOctets') else self.value(value))
                if parsed is None:
                    return result
                result[key[len(root)+1:]] = parsed
                if len(result) > self.max_rows:
                    raise SnmpError('SNMP_TABLE_LIMIT')
        return result


async def collect(host, profile, *, system_only=False, discovery=False):
    """Resolve once, enforce every DNS answer's CIDR, then connect to pinned IP."""
    from pysnmp.hlapi.v3arch.asyncio import (SnmpEngine, CommunityData, UsmUserData,
        UdpTransportTarget, Udp6TransportTarget, ContextData,
        usmHMAC192SHA256AuthProtocol, usmAesCfb128Protocol)
    engine = None
    try:
        cfg = Settings.from_env()
        addresses = await asyncio.wait_for(asyncio.to_thread(resolve_host_addresses, host), cfg.dns_timeout_sec)
        validate_address_scope(addresses, cfg.allowed_networks)
        ip = str(next((a for a in addresses if a.version == 4), addresses[0]))
        secret = load_secret(profile.secret_ref)
        if profile.version == '3':
            auth = UsmUserData(secret['username'], secret['auth_key'], secret['priv_key'],
                authProtocol=usmHMAC192SHA256AuthProtocol, privProtocol=usmAesCfb128Protocol)
            if len(secret['auth_key']) < 8 or len(secret['priv_key']) < 8:
                raise SnmpError('SECRET_INVALID')
        else:
            auth = CommunityData(secret['community'], mpModel=1)
        engine = SnmpEngine()
        transport = Udp6TransportTarget if ':' in ip else UdpTransportTarget
        target = await transport.create((ip, profile.port), timeout=profile.timeout_seconds, retries=0)
        reader = Reader(engine, auth, target, ContextData(contextName=getattr(profile,'context_name','')), profile.max_rows)
        async with asyncio.timeout(profile.deadline_seconds):
            values = await reader.get(list(SYSTEM.values()))
            system = dict(zip(SYSTEM, values))
            if system['uptime_ticks'] is None:
                raise SnmpError('SNMP_SYSTEM_UNSUPPORTED')
            if system_only:
                return {'system':system}
            interfaces, missing = {}, []
            for field, oid in COLUMNS.items():
                rows = await reader.walk(oid)
                if not rows:
                    missing.append(field)
                for index, value in rows.items():
                    if index.isdigit():
                        interfaces.setdefault(index, {'if_index':int(index)})[field] = value
            for row in interfaces.values():
                if row.get('high_speed_mbps'):
                    row['speed_bps'] = row['high_speed_mbps'] * 1_000_000
                elif row.get('speed_bps') == 4294967295:
                    row['speed_bps'] = None
            bridge = await reader.walk('1.3.6.1.2.1.17.1.4.1.2')
            qports = await reader.walk('1.3.6.1.2.1.17.7.1.2.2.1.2')
            qstates = await reader.walk('1.3.6.1.2.1.17.7.1.2.2.1.3') if qports else {}
            vlans = await reader.walk('1.3.6.1.2.1.17.7.1.4.2.1.3') if qports else {}
            macs = []
            if qports:
                fdb_vlans = {}
                for index, fdb in vlans.items():
                    fdb_vlans.setdefault(str(fdb), []).append(int(index.split('.')[-1]))
                for index, port in qports.items():
                    parts = index.split('.')
                    if len(parts) == 7 and qstates.get(index) == 3:
                        macs.append({'mac':':'.join(f'{int(n):02x}' for n in parts[1:]),
                            'bridge_port':port, 'if_index':bridge.get(str(port)),
                            'fdb_id':int(parts[0]), 'vlans':fdb_vlans.get(parts[0], [])})
            else:
                ports = await reader.walk('1.3.6.1.2.1.17.4.3.1.2')
                states = await reader.walk('1.3.6.1.2.1.17.4.3.1.3') if ports else {}
                for index, port in ports.items():
                    if len(index.split('.')) == 6 and states.get(index) == 3:
                        macs.append({'mac':':'.join(f'{int(n):02x}' for n in index.split('.')),
                            'bridge_port':port, 'if_index':bridge.get(str(port)), 'vlans':[]})
            if discovery:
                extra = await discovery_tables(reader, list(interfaces.values()))
                return {'system':system,'interfaces':list(interfaces.values()),'macs':macs,**extra,'source':'snmp'}
            # Standard HOST-RESOURCES-MIB CPU; no vendor values guessed.
            cpu = await reader.walk('1.3.6.1.2.1.25.3.3.1.2')
            storage = {}
            for field, oid in {'type':'2','allocation_units':'4','size':'5','used':'6'}.items():
                for index, value in (await reader.walk('1.3.6.1.2.1.25.2.3.1.'+oid)).items():
                    storage.setdefault(index, {})[field] = value
            memory = [row for row in storage.values() if row.get('type') == '1.3.6.1.2.1.25.2.1.2']
            models = await reader.walk('1.3.6.1.2.1.47.1.1.1.1.13')
            classes = await reader.walk('1.3.6.1.2.1.47.1.1.1.1.5') if models else {}
            system['model'] = next((v for k,v in models.items() if classes.get(k) == 3 and v), None)
            sensors = {}
            for field, col in {'type':1,'scale':2,'precision':3,'value':4,'status':5}.items():
                for index, value in (await reader.walk(f'1.3.6.1.2.1.99.1.1.1.{col}')).items():
                    sensors.setdefault(index, {})[field] = value
            temperatures = []
            for index, row in sensors.items():
                if row.get('type') == 8 and row.get('status') == 1 and all(k in row for k in ('scale','precision','value')):
                    scale = (row['scale'] - 9) * 3
                    if -24 <= scale <= 24 and -8 <= row['precision'] <= 9:
                        temperatures.append({'sensor_index':index, 'celsius':row['value'] * 10**(scale-row['precision'])})
            return {'system':system, 'interfaces':list(interfaces.values()), 'macs':macs,
                'cpu_percent':sum(cpu.values()) / len(cpu) if cpu else None,
                'memory':memory or None, 'temperatures':temperatures or None,
                'unsupported_columns':missing, 'source':'snmp', 'interface_inventory_complete':bool(interfaces)}
    except SnmpError:
        raise
    except TimeoutError:
        raise SnmpError('SNMP_TIMEOUT') from None
    except ValueError:
        raise SnmpError('TARGET_OR_SECRET_INVALID') from None
    except (KeyError, TypeError):
        raise SnmpError('SECRET_INVALID') from None
    except Exception:
        # PySNMP exception strings may contain authentication material.
        raise SnmpError('SNMP_COLLECTION_FAILED') from None
    finally:
        if engine is not None:
            engine.close_dispatcher()


async def discovery_tables(reader, interfaces):
    """Only IPv4 neighbors with valid ARP types; LLDP local identifiers are not ifIndex."""
    import ipaddress
    neighbors=[]
    local_macs=await reader.walk('1.3.6.1.2.1.2.2.1.6',physical=True)
    local_ips=await reader.walk('1.3.6.1.2.1.4.20.1.2')
    local_addresses=[{'ip':str(ipaddress.IPv4Address(index)),'if_index':ifindex,'mac':local_macs.get(str(ifindex))}
                     for index,ifindex in local_ips.items() if len(index.split('.'))==4]
    physical=await reader.walk('1.3.6.1.2.1.4.35.1.4',physical=True)
    types=await reader.walk('1.3.6.1.2.1.4.35.1.6') if physical else {}
    states=await reader.walk('1.3.6.1.2.1.4.35.1.7') if physical else {}
    for index,mac in physical.items():
        parts=index.split('.')
        if len(parts)==7 and parts[1:3]==['1','4'] and types.get(index) in (3,4) and states.get(index) in (1,2,3,4,6):
            neighbors.append({'ip':str(ipaddress.IPv4Address(bytes(map(int,parts[3:])))),
                              'mac':mac,'if_index':int(parts[0]),'table':'ipNetToPhysical'})
    legacy=await reader.walk('1.3.6.1.2.1.4.22.1.2',physical=True)
    legacy_types=await reader.walk('1.3.6.1.2.1.4.22.1.4') if legacy else {}
    for index,mac in legacy.items():
        parts=index.split('.')
        if len(parts)==5 and legacy_types.get(index) in (3,4):
            neighbors.append({'ip':str(ipaddress.IPv4Address(bytes(map(int,parts[1:])))),
                              'mac':mac,'if_index':int(parts[0]),'table':'ipNetToMedia'})
    remote=await reader.walk('1.0.8802.1.1.2.1.4.1.1.4')
    capabilities=await reader.walk('1.0.8802.1.1.2.1.4.1.1.12',physical=True) if remote else {}
    local_ids=await reader.walk('1.0.8802.1.1.2.1.3.7.1.3') if remote else {}
    local_types=await reader.walk('1.0.8802.1.1.2.1.3.7.1.2') if remote else {}
    uplinks=set(); unresolved=[]
    for index in remote:
        parts=index.split('.')
        if len(parts)!=3: continue
        # LLDP may come from a workstation. Only bridge/router enabled bits establish an uplink.
        caps=str(capabilities.get(index,''))
        try: network_peer=bool(int(caps.split(':')[0],16) & 0x28)
        except ValueError: network_peer=False
        if not network_peer: continue
        local=parts[1]
        field={5:'name',1:'alias'}.get(local_types.get(local))
        matches=[i['if_index'] for i in interfaces if field and i.get(field) and i[field]==local_ids.get(local)]
        if len(matches)==1: uplinks.add(matches[0])
        else: unresolved.append(local)
    return {'neighbors':neighbors,'local_addresses':local_addresses,'lldp_uplinks':sorted(uplinks),
            'lldp_unresolved_local_ports':sorted(set(unresolved))}
