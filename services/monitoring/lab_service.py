"""Saved lab evidence only; room membership never authorizes monitoring."""
import hashlib
import json
from datetime import datetime
from collections import Counter
from sqlalchemy import select, func
from services.monitoring.models import (Device, InventoryAsset, LabRoom, LabMembership,
    CheckResult, SnmpProfile, SnmpSnapshot, utcnow, utc_timestamp)
from shared.timestamps import utc_iso
from services.monitoring.snmp_service import current_snapshot

STATES = ('responsive', 'no_response', 'unknown', 'stale', 'unmonitored', 'identity_review')
NOTICE = 'Không phản hồi ICMP chưa đủ kết luận máy đã tắt hoặc mất Internet. Vị trí cổng là bằng chứng, chưa xác minh kết nối vật lý trực tiếp.'


def fresh(value, seconds=900):
    try:
        at = utc_timestamp(datetime.fromisoformat(value)) if isinstance(value, str) else utc_timestamp(value)
        return at is not None and 0 <= (utcnow()-at).total_seconds() <= seconds
    except (ValueError, TypeError):
        return False


def room_json(room):
    return {key:getattr(room, key) for key in ('id','name','location','expected_count','switch_id',
        'port_indexes','uplink_indexes','archived','revision')}


def asset_views(session, assets):
    ids = {a.monitoring_device_id for a in assets if a.monitoring_device_id}
    devices = {d.id:d for d in session.scalars(select(Device).where(Device.id.in_(ids)))} if ids else {}
    ranked = select(CheckResult.id, func.row_number().over(partition_by=CheckResult.device_id,
        order_by=(CheckResult.checked_at.desc(), CheckResult.id.desc())).label('position')).join(
            Device, Device.id == CheckResult.device_id).where(Device.id.in_(ids),
            CheckResult.identity_revision == Device.identity_revision,
            CheckResult.target_host == Device.host).subquery()
    checks = {c.device_id:c for c in session.scalars(select(CheckResult).join(ranked,
        ranked.c.id == CheckResult.id).where(ranked.c.position == 1))} if ids else {}
    result = []
    for asset in assets:
        data = asset.latest
        device = devices.get(asset.monitoring_device_id)
        check = checks.get(asset.monitoring_device_id)
        state, response = 'unknown', None
        measured = check.checked_at if check else None
        stale = not fresh(asset.last_seen_at)
        if device and (device.identity_blocked or device.host != data.get('ip') or data.get('conflict')):
            state = 'identity_review'
        elif not device or not device.enabled or not device.authorized:
            state = 'unmonitored'
        elif check:
            response = check.ok if check.ok or check.error_code in ('ICMP_UNREACHABLE','TIMEOUT','TCP_UNAVAILABLE') else None
            stale = not fresh(check.checked_at, max(180, device.interval_seconds*3))
            state = 'stale' if stale else 'responsive' if response is True else 'no_response' if response is False else 'unknown'
        elif stale:
            state = 'stale'
        result.append({'id':asset.id, 'ip':data.get('ip'), 'mac':asset.mac, 'hostname':data.get('hostname'),
            'location':data.get('location',{}), 'state':state, 'response':response, 'stale':stale,
            'measured_at':utc_iso(measured), 'last_seen_at':utc_iso(asset.last_seen_at),
            'last_probe_at':data.get('last_probe_at') or data.get('observed_at'),
            'discovery_response':data.get('responsive'), 'monitoring_device_id':asset.monitoring_device_id,
            'monitoring_name':device.name if device else None, 'monitoring_host':device.host if device else None,
            'binding_ended_at':utc_iso(asset.binding_ended_at),
            'identity_revision':device.identity_revision if device else None,
            'identity_blocked':bool(device and device.identity_blocked), 'conflict':bool(data.get('conflict')),
            'error_code':check.error_code if check else None})
    return result


def counts(views):
    values = Counter(a['state'] for a in views)
    return {'assigned':len(views), **{key:values[key] for key in STATES}}


def switch_evidence(session, room):
    if not room.switch_id:
        return None
    device = session.get(Device, room.switch_id)
    if not device:
        return None
    profile = session.get(SnmpProfile, room.switch_id)
    row = session.scalar(select(SnmpSnapshot).where(SnmpSnapshot.device_id == room.switch_id)
        .order_by(SnmpSnapshot.id.desc()).limit(1))
    current = current_snapshot(row, profile, device)
    usable = bool(current and profile.enabled and device.enabled and device.authorized and not device.identity_blocked)
    stale = not (row and fresh(row.measured_at, max(180, profile.interval_seconds*3) if profile else 180))
    ports = []
    if usable and row.ok:
        for port in row.data.get('interfaces',[]):
            if port.get('if_index') in room.uplink_indexes:
                ports.append({key:port.get(key) for key in ('if_index','name','admin_status','oper_status',
                    'speed_bps','in_bps','out_bps','in_utilization_percent','out_utilization_percent')})
    state = ('unmonitored' if not profile or not profile.enabled or not device.enabled or not device.authorized else
             'identity_review' if device.identity_blocked else 'unknown' if not current else 'stale' if stale else
             'responsive' if row.ok else 'no_response')
    return {'id':device.id, 'name':device.name, 'host':device.host, 'state':state,
        'measured_at':utc_iso(row.measured_at) if row else None, 'uplinks':ports,
        'error_code':row.error_code if row and current else None, 'stale':stale, 'source':'SNMP'}


def suggestion_for(session, asset, rooms, membership=None):
    location = asset.latest.get('location',{})
    observed = location.get('observed_at') or asset.latest.get('observed_at')
    if (not asset.mac or asset.binding_ended_at or asset.latest.get('conflict') or not fresh(observed) or
        location.get('status') != 'candidate' or len(location.get('candidates',[])) != 1):
        return None
    candidate = location['candidates'][0]
    if any(c.get('switch_id') == candidate.get('switch_id') and c.get('if_index') == candidate.get('if_index')
           for c in location.get('excluded_uplinks',[])):
        return None
    matches = [r for r in rooms if not r.archived and r.switch_id == candidate.get('switch_id') and
        candidate.get('if_index') not in r.uplink_indexes and
        (not r.port_indexes or candidate.get('if_index') in r.port_indexes)]
    if not matches:
        return None
    evidence = {'asset_id':asset.id, 'mac':asset.mac, 'ip':asset.latest.get('ip'), 'location':location,
        'observed_at':observed, 'membership':membership.room_id if membership else None,
        'rooms':[(r.id,r.revision) for r in matches]}
    digest = hashlib.sha256(json.dumps(evidence, sort_keys=True, separators=(',',':')).encode()).hexdigest()
    return {'asset_id':asset.id,'mac':asset.mac,'ip':asset.latest.get('ip'),'hostname':asset.latest.get('hostname'),
        'candidate':candidate,'observed_at':observed,'room_ids':[r.id for r in matches],
        'room_names':[r.name for r in matches], 'ambiguous':len(matches) != 1,
        'current_room_id':membership.room_id if membership else None, 'digest':digest,
        'direct_attachment_verified':False}
