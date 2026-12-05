"""SNMP persistence, independent leases and incident streams in the existing worker."""
import asyncio
from datetime import timedelta
from types import SimpleNamespace
from sqlalchemy import select, or_

from services.monitoring.models import (Device, SnmpProfile, SnmpSnapshot, SnmpSignal,
    Incident, AuditLog, utcnow, utc_timestamp)
from services.monitoring.snmp_collector import collect, counter_rate, SnmpError
from services.monitoring.incidents import _queue_notification
from shared.timestamps import utc_iso


def snapshot_json(row):
    return {'id':row.id, 'measured_at':utc_iso(row.measured_at), 'ok':row.ok,
            'error_code':row.error_code, 'data':row.data, 'source':'snmp'}


def current_snapshot(row, profile, device):
    return bool(row and profile and device and not device.identity_blocked and
        row.profile_revision == profile.revision and row.target_host == device.host and
        (not device.identity_changed_at or utc_timestamp(row.measured_at) >= utc_timestamp(device.identity_changed_at)))


def snmp_evidence(session, device_id, limit=20, before_id=None):
    profile = session.get(SnmpProfile,device_id)
    device = session.get(Device,device_id)
    rows = session.scalars(select(SnmpSnapshot).where(SnmpSnapshot.device_id == device_id,
        SnmpSnapshot.id < before_id if before_id else True).order_by(SnmpSnapshot.id.desc()).limit(limit)).all()
    return {'device_id':device_id, 'source':'postgresql.snmp_snapshots',
        'snapshots':[{**snapshot_json(row), 'current_configuration':current_snapshot(row,profile,device)} for row in rows],
        'next_before_id':rows[-1].id if len(rows) == limit else None,
        'notice':'Saved measurements only. Missing values are unknown. Causes require separate verification.'}


def signal(session, device, source, bad, measured_at):
    state = session.get(SnmpSignal, (device.id, source))
    if state is None:
        state = SnmpSignal(device_id=device.id, source=source, failures=0, successes=0)
        session.add(state)
    state.failures = state.failures + 1 if bad else 0
    state.successes = 0 if bad else state.successes + 1
    incident = session.scalar(select(Incident).where(Incident.device_id == device.id,
        Incident.source == source, Incident.recovered_at.is_(None)).with_for_update())
    if incident and not bad and state.successes >= 2:
        incident.recovered_at = measured_at
        incident.recovery_count = state.successes
        event = 'recovered'
    elif incident:
        incident.failure_count = state.failures
        incident.recovery_count = state.successes
        return
    elif bad and state.failures >= 3:
        incident = Incident(device_id=device.id, source=source, opened_at=measured_at,
            summary=f'{device.name}: {source} measured failure', severity='warning',
            failure_count=state.failures, recovery_count=0)
        session.add(incident)
        event = 'opened'
    else:
        return
    session.flush()
    _queue_notification(session, incident, event)
    session.add(AuditLog(actor='monitor', action='incident.'+event, object_type='incident',
        object_id=incident.id, detail={'device_id':device.id, 'source':source}))


def add_rates(data, previous, measured_at):
    old = {str(row['if_index']):row for row in previous.data.get('interfaces', [])} if previous else {}
    elapsed = (measured_at - utc_timestamp(previous.measured_at)).total_seconds() if previous else 0
    old_uptime = previous.data.get('system', {}).get('uptime_ticks') if previous else None
    new_uptime = data.get('system', {}).get('uptime_ticks')
    # Uptime wrap is conservatively treated as a discontinuity too.
    reboot = old_uptime is None or new_uptime is None or new_uptime < old_uptime
    for row in data.get('interfaces', []):
        before = old.get(str(row['if_index']), {})
        changed = (reboot or row.get('discontinuity_ticks') is None or
            row.get('discontinuity_ticks') != before.get('discontinuity_ticks') or
            row.get('speed_bps') != before.get('speed_bps') or
            row.get('name') != before.get('name') or row.get('description') != before.get('description'))
        for direction in ('in','out'):
            bits = 64 if row.get(direction+'_octets64') is not None else 32
            key = f'{direction}_octets{bits}'
            rate = counter_rate(before.get(key), row.get(key), elapsed, bits, row.get('speed_bps'), discontinuity=changed)
            row[direction+'_bps'] = rate
            row[direction+'_utilization_percent'] = rate / row['speed_bps'] * 100 if rate is not None and row.get('speed_bps') else None


def claim_snmp_due(sessions, limit):
    now = utcnow()
    with sessions() as session:
        profiles = session.scalars(select(SnmpProfile).join(Device, Device.id == SnmpProfile.device_id)
            .where(SnmpProfile.enabled.is_(True), Device.enabled.is_(True), Device.authorized.is_(True),
                Device.identity_blocked.is_(False),
                Device.target_scope == 'network', Device.target_kind.in_(['router','switch']),
                or_(SnmpProfile.next_poll_at.is_(None), SnmpProfile.next_poll_at <= now))
            .order_by(SnmpProfile.next_poll_at.asc().nullsfirst(), SnmpProfile.device_id)
            .limit(limit).with_for_update(skip_locked=True)).all()
        claims = []
        for profile in profiles:
            lease = now + timedelta(seconds=profile.deadline_seconds + 30)
            profile.next_poll_at = lease
            claims.append((profile.device_id, profile.revision, lease))
        session.commit()
        return claims


async def poll_snmp(sessions, claim):
    device_id, revision, lease = claim
    with sessions() as session:
        profile = session.get(SnmpProfile, device_id)
        device = session.get(Device, device_id)
        if not profile or profile.revision != revision or not device or not device.enabled or not device.authorized:
            return
        from services.monitoring.identity_guard import probe_allowed
        if not probe_allowed(session, device):
            return
        host = device.host
        identity_revision = device.identity_revision
        cfg = SimpleNamespace(**{c.name:getattr(profile,c.name) for c in SnmpProfile.__table__.columns})
    started = utcnow()
    try:
        data = await collect(host, cfg)
        error = None
    except SnmpError as exc:
        data, error = {}, str(exc)
    with sessions() as session:
        device = session.scalar(select(Device).where(Device.id == device_id).with_for_update())
        profile = session.scalar(select(SnmpProfile).where(SnmpProfile.device_id == device_id).with_for_update())
        # Fence late results after edits, disable, delete or an expired/reclaimed lease.
        if (not profile or profile.revision != revision or utc_timestamp(profile.next_poll_at) != lease or
            not device or device.host != host or not device.enabled or not device.authorized or device.identity_blocked or
            device.identity_revision != identity_revision or
            device.target_scope != 'network' or device.target_kind not in ('router','switch') or not profile.enabled):
            return
        previous = session.scalar(select(SnmpSnapshot).where(SnmpSnapshot.device_id == device_id)
            .order_by(SnmpSnapshot.id.desc()).limit(1))
        baseline = previous if previous and previous.ok and current_snapshot(previous,profile,device) else None
        if not error:
            add_rates(data, baseline, started)
        row = SnmpSnapshot(device_id=device_id, measured_at=started, ok=error is None,
            error_code=error, data=data, profile_revision=revision, target_host=host)
        session.add(row)
        signal(session, device, 'snmp', bool(error), started)
        valid_ports = set()
        if not error:
            interfaces = {r['if_index']:r for r in data.get('interfaces', [])}
            for index in profile.watched_interfaces:
                port = interfaces.get(index)
                # Unknown or admin-down is not proof of a failed link.
                if port and port.get('admin_status') == 1 and port.get('oper_status') in (1,2,7):
                    valid_ports.add(f'snmp:if:{index}')
                    signal(session, device, f'snmp:if:{index}', port['oper_status'] != 1, started)
        for state in session.scalars(select(SnmpSignal).where(SnmpSignal.device_id == device_id)):
            if state.source.startswith('snmp:if:') and state.source not in valid_ports:
                state.failures = state.successes = 0
        profile.next_poll_at = utcnow() + timedelta(seconds=profile.interval_seconds)
        session.commit()
        return row.id
