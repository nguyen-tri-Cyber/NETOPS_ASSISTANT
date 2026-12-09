"""Durable, source-labelled inventory. No network I/O and no implicit authorization."""
import ipaddress
import re
from datetime import datetime, timedelta
from collections import defaultdict
from sqlalchemy import select, text, or_
from services.monitoring.models import (InventoryAsset, DiscoveryObservation, DiscoveryScope,
    Device, utcnow, utc_timestamp)
from shared.timestamps import utc_iso

BINDING_MAX_AGE = timedelta(minutes=15)


def binding_observed_at(asset):
    value = asset.latest.get('ip_observed_at')
    try:
        return utc_timestamp(datetime.fromisoformat(value))
    except (TypeError, ValueError):
        return None


def lock_discovery(session):
    """Serialize discovery writes across workers/API processes, never across network I/O."""
    if session.bind.dialect.name=='postgresql':
        session.execute(text('SELECT pg_advisory_xact_lock(78140909)'))


def normalize_mac(value):
    value = str(value or '').lower()
    if value.startswith('0x'):
        value = value[2:]
    value = re.sub(r'[:.\-]', '', value)
    if not re.fullmatch('[0-9a-f]{12}', value) or int(value[:2],16) & 1 or int(value,16) == 0:
        return None
    return ':'.join(value[i:i+2] for i in range(0,12,2))


def location_index(tables):
    locations={}
    for table in tables:
        ports = defaultdict(set)
        for row in table.get('macs',[]):
            if row.get('if_index') and normalize_mac(row.get('mac')):
                ports[row['if_index']].add(normalize_mac(row['mac']))
        for row in table.get('macs',[]):
            mac=normalize_mac(row.get('mac'))
            if not mac or not row.get('if_index'):
                continue
            state=locations.setdefault(mac,{'candidates':[],'excluded_uplinks':[],'shared':False})
            item = {'switch_id':table['device_id'], 'if_index':row['if_index'], 'vlans':row.get('vlans',[])}
            if row['if_index'] in table.get('uplinks',[]):
                if item not in state['excluded_uplinks']: state['excluded_uplinks'].append(item)
            else:
                if item not in state['candidates']: state['candidates'].append(item)
                state['shared'] |= len(ports[row['if_index']]) > 1
    for state in locations.values():
        count=len({(r['switch_id'],r['if_index']) for r in state['candidates']})
        shared=state.pop('shared')
        state['status']='unknown' if not count else 'ambiguous' if count>1 else 'shared_port' if shared else 'candidate'
        state['direct_attachment_verified']=False
    return locations


def locate(mac, tables):
    index=tables if isinstance(tables,dict) else location_index(tables)
    return index.get(mac,{'status':'unknown','candidates':[],'excluded_uplinks':[],'direct_attachment_verified':False})


def save_observations(session, scope, rows, measured_at, job_id=None, tables=None):
    """Caller locks scope. Reconcile a complete batch so duplicate IPs never merge MACs."""
    network = ipaddress.ip_network(scope.cidr)
    locations=tables if isinstance(tables,dict) else location_index(tables or [])
    grouped = defaultdict(list)
    for raw in rows:
        row = dict(raw)
        ip = str(ipaddress.ip_address(row['ip'])) if row.get('ip') else None
        if ip and ipaddress.ip_address(ip) not in network:
            continue
        mac = normalize_mac(row.get('mac'))
        if row.get('mac') and not mac:
            continue
        row.update(ip=ip,mac=mac)
        if ip or mac: grouped[(ip,mac)].append(row)
    ip_macs = defaultdict(set)
    for ip,mac in grouped:
        if ip and mac: ip_macs[ip].add(mac)
    # Attach ICMP/PTR evidence to a single MAC binding in this batch only.
    for (ip,mac), evidence in list(grouped.items()):
        if mac is None and len(ip_macs[ip])==1:
            target_mac=next(iter(ip_macs[ip]))
            grouped[(ip,target_mac)].extend(evidence)
            del grouped[(ip,mac)]
    mac_ips=defaultdict(set)
    for ip,mac in grouped:
        if mac and ip: mac_ips[mac].add(ip)
    existing = session.scalars(select(InventoryAsset).where(InventoryAsset.scope_id==scope.id)).all()
    by_key = {a.identity_key:a for a in existing}
    # MAC evidence first: provisional IP identities can then be promoted safely.
    written = 0
    for (ip,mac), evidence in sorted(grouped.items(),key=lambda r:r[0][1] is None):
        positive = any(r.get('responsive') is True or r['source'] != 'icmp' for r in evidence)
        key = 'mac:'+mac if mac else 'ip:'+ip
        asset = by_key.get(key)
        if mac and not asset and len(ip_macs[ip])==1:
            provisional = by_key.get('ip:'+ip)
            if provisional and not provisional.mac:
                asset = provisional
                by_key.pop(asset.identity_key)
                asset.identity_key,asset.mac = key,mac
                by_key[key] = asset
        if not mac and not asset:
            matches = [a for a in by_key.values() if not a.binding_ended_at and a.latest.get('ip') == ip]
            if len(matches)==1 and len(ip_macs[ip]) <= 1:
                asset=matches[0]
        if asset is None:
            if not positive: continue
            if len(by_key) >= 10000:
                raise ValueError('INVENTORY_LIMIT')
            asset=InventoryAsset(scope_id=scope.id,identity_key=key,mac=mac,
                first_seen_at=measured_at,last_seen_at=measured_at,latest={})
            session.add(asset);session.flush();by_key[key]=asset
        # An older imported lease must not replace newer observations.
        latest_at = utc_timestamp(asset.last_seen_at)
        ended_at = utc_timestamp(asset.binding_ended_at)
        current_observation = measured_at >= latest_at and (ended_at is None or (mac is not None and measured_at > ended_at))
        data = {'ip':ip, 'mac':asset.mac, 'sources':sorted({r['source'] for r in evidence}),
                'evidence':evidence, 'observed_at':utc_iso(measured_at),
                'conflict':len(ip_macs[ip])>1 or len(mac_ips[mac])>1,
                'ips':sorted(mac_ips[mac]) if mac else [ip],
                'ip_observed_at':utc_iso(measured_at), 'hostname':None, 'device_type':'unknown',
                'location':locate(asset.mac,locations)}
        if asset.mac and not mac:
            # An echo/PTR response at an old address does not refresh its hardware binding.
            data['ip_observed_at']=asset.latest.get('ip_observed_at',utc_iso(asset.last_seen_at))
            data['ip_mac_binding_current']=False
        else:
            data['ip_mac_binding_current']=bool(mac)
        if mac and ip and current_observation:
            for other in by_key.values():
                if other.id==asset.id or other.binding_ended_at or other.mac in (None,mac) or other.latest.get('ip')!=ip:
                    continue
                bound = binding_observed_at(other)
                if bound and bound > measured_at - BINDING_MAX_AGE:
                    data['conflict']=True
                    data['ip_reuse_detected']=True
                    other.latest={**other.latest,'conflict':True,'ip_reuse_detected':True}
        hosts = sorted({r['hostname'] for r in evidence if r.get('hostname')})
        data['hostname'] = hosts[0] if len(hosts)==1 else None
        data['hostname_candidates'] = hosts
        for field in ('responsive','error_code','latency_ms','device_type'):
            values=[r[field] for r in evidence if field in r]
            if values: data[field]=values[-1]
        if data['device_type']!='unknown':
            data['classification_source']='admin.monitored_inventory'
        # DNS-only rows never assert current reachability; every refresh replaces stale location/type.
        if current_observation:
            if not positive:
                data={**asset.latest, 'responsive':False, 'error_code':data.get('error_code'),
                      'last_probe_at':utc_iso(measured_at)}
            else:
                asset.last_seen_at=measured_at
                if mac:
                    asset.binding_ended_at = None
            asset.latest=data
        session.add(DiscoveryObservation(asset_id=asset.id,job_id=job_id,observed_at=measured_at,
                                        data={**data,'evidence':evidence}))
        written+=1
    session.flush()
    from services.monitoring.identity_guard import reconcile_identities
    reconcile_identities(session)
    return written


def asset_json(session, asset, *, scopes=None, devices=None, duplicates=None):
    device = (devices.get(asset.monitoring_device_id) if devices is not None else session.get(Device,asset.monitoring_device_id)) if asset.monitoring_device_id else None
    age=(utcnow()-utc_timestamp(asset.last_seen_at)).total_seconds()
    scope=scopes.get(asset.scope_id) if scopes is not None else session.get(DiscoveryScope,asset.scope_id)
    stale=age > max(900, (scope.interval_seconds if scope else 3600)*2)
    if duplicates is None:
        duplicates={asset.mac:list(session.scalars(select(InventoryAsset.id).where(
            InventoryAsset.mac==asset.mac,InventoryAsset.id!=asset.id).limit(50)))} if asset.mac else {}
    observed = binding_observed_at(asset)
    return {'id':asset.id,'scope_id':asset.scope_id,'mac':asset.mac,
        'binding_ended_at':utc_iso(asset.binding_ended_at),
        'can_retire_binding':bool(asset.mac and asset.latest.get('ip') and not asset.binding_ended_at
                                  and observed and utcnow() - observed > BINDING_MAX_AGE),
        'possible_duplicate_asset_ids':[i for i in duplicates.get(asset.mac,[]) if i!=asset.id],
        'first_seen_at':utc_iso(asset.first_seen_at),'last_seen_at':utc_iso(asset.last_seen_at),
        'stale':stale,'latest':asset.latest,'monitoring_device_id':asset.monitoring_device_id,
        'monitoring_host':device.host if device else None,
        'identity_revision':device.identity_revision if device else None,
        'identity_blocked':bool(device and device.identity_blocked),
        'ip_change_requires_review':bool(device and (device.identity_blocked or device.host!=asset.latest.get('ip')))}


def inventory_evidence(session, limit=50, before_id=None, scope_id=None, search=None):
    query=select(InventoryAsset)
    if before_id: query=query.where(InventoryAsset.id<before_id)
    if scope_id: query=query.where(InventoryAsset.scope_id==scope_id)
    if search:
        query=query.where(or_(InventoryAsset.identity_key.contains(search.lower(),autoescape=True),
            InventoryAsset.latest['ip'].as_string().contains(search,autoescape=True),
            InventoryAsset.latest['hostname'].as_string().ilike('%'+search.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%',escape='\\')))
    rows=session.scalars(query.order_by(InventoryAsset.id.desc()).limit(limit+1)).all()
    scopes={s.id:s for s in session.scalars(select(DiscoveryScope).where(DiscoveryScope.id.in_({a.scope_id for a in rows})))} if rows else {}
    devices={d.id:d for d in session.scalars(select(Device).where(Device.id.in_({a.monitoring_device_id for a in rows if a.monitoring_device_id})))} if rows else {}
    duplicates=defaultdict(list)
    if rows:
        for aid,mac in session.execute(select(InventoryAsset.id,InventoryAsset.mac).where(InventoryAsset.mac.in_({a.mac for a in rows if a.mac}))):
            duplicates[mac].append(aid)
    return {'source':'postgresql.discovery','assets':[asset_json(session,a,scopes=scopes,devices=devices,duplicates=duplicates) for a in rows[:limit]],
        'next_before_id':rows[limit-1].id if len(rows)>limit else None,
        'notice':'Saved evidence only; cache entries and failed ICMP do not establish online/offline, Internet status or direct attachment.'}
