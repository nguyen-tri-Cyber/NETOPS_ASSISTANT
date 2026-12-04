"""Explicitly scoped layer-3 discovery; never reads a Docker/VM neighbor cache."""
import asyncio
import ipaddress
import socket
from types import SimpleNamespace
from services.mcp_tools.config import Settings
from services.monitoring.probe import probe
from services.monitoring.snmp_collector import collect, SnmpError
from services.monitoring.discovery_service import normalize_mac
from services.monitoring.models import utcnow
from shared.timestamps import utc_iso


def validate_network(cidr):
    net=ipaddress.ip_network(cidr,strict=True)
    if net.version!=4 or net.num_addresses>1024:
        raise ValueError('IPv4 CIDR must contain at most 1024 addresses')
    if net.network_address.is_multicast or net.network_address.is_unspecified or net.network_address.is_link_local:
        raise ValueError('Unsupported discovery network')
    if not any(net.version==n.version and net.subnet_of(n) for n in Settings.from_env().allowed_networks):
        raise ValueError('Discovery CIDR outside ALLOWED_NETWORKS')
    return net


async def reverse_name(ip, timeout):
    try:
        name,_=await asyncio.wait_for(asyncio.get_running_loop().getnameinfo((ip,0),socket.NI_NAMEREQD),timeout)
        # Treat PTR as a name observation, never resolve it as a new scan target.
        return name[:253]
    except (OSError,TimeoutError):
        return None


async def scan(cidr, settings, switches):
    net=validate_network(cidr)
    concurrency=max(1,min(32,int(settings.get('concurrency',8))))
    timeout=max(.2,min(3,float(settings.get('timeout_seconds',1))))
    results=[];tables=[];errors=[]
    semaphore=asyncio.Semaphore(concurrency)
    async def host(ip):
        async with semaphore:
            target=SimpleNamespace(host=str(ip),service_type='icmp',authorized=True,enabled=True,
                timeout_seconds=timeout,target_scope='network')
            result=await probe(target)
            row={'ip':str(ip),'source':'icmp','responsive':result.ok,
                 'error_code':result.error_code,'latency_ms':result.latency_ms}
            # Negative ICMP still allows ARP/DHCP identity elsewhere; DNS isn't liveness.
            if settings.get('reverse_dns',True):
                name=await reverse_name(str(ip),min(timeout,1))
                if name: results.append({'ip':str(ip),'source':'dns.ptr','hostname':name})
            results.append(row)
    async def switch(item):
        async with snmp_slots:
            try:
                data=await collect(item['host'],item['profile'],discovery=True)
                try:
                    local_ip=ipaddress.ip_address(item['host'])
                except ValueError:
                    local_ip=None
                if local_ip and local_ip in net:
                    local=next((n for n in data.get('local_addresses',[]) if n['ip']==str(local_ip)),{})
                    results.append({'ip':str(local_ip),'mac':local.get('mac'),'hostname':data.get('system',{}).get('name'),
                        'source':'snmp.system','observer_device_id':item['device_id'],
                        'device_type':item.get('kind','unknown'),'classification_source':'admin.monitored_inventory',
                        'object_id':data.get('system',{}).get('object_id')})
                table={'device_id':item['device_id'],'macs':data.get('macs',[]),
                       'uplinks':sorted(set(data.get('lldp_uplinks',[])+item.get('uplinks',[]))),
                       'observed_at':utc_iso(utcnow()),
                       'lldp_unresolved_local_ports':data.get('lldp_unresolved_local_ports',[])}
                tables.append(table)
                for neighbor in data.get('neighbors',[]):
                    ip=ipaddress.ip_address(neighbor['ip'])
                    if ip in net and normalize_mac(neighbor.get('mac')):
                        results.append({**neighbor,'source':'snmp.arp','observer_device_id':item['device_id']})
            except SnmpError as exc:
                errors.append({'device_id':item['device_id'],'code':str(exc)})
    snmp_slots=asyncio.Semaphore(2)
    try:
        async with asyncio.timeout(180):
            await asyncio.gather(*(host(ip) for ip in net.hosts()),*(switch(s) for s in switches[:16]))
    except TimeoutError:
        errors.append({'code':'DISCOVERY_DEADLINE'})
    return results,tables,errors
