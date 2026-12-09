"""Persistent identity fences. No probes, no implicit retargeting or authorization."""
from sqlalchemy import select
from services.monitoring.models import Device, InventoryAsset, AuditLog, utcnow
from services.monitoring.incidents import supersede_availability_incidents


def other_mac_binding(session, asset, ip):
    query = select(InventoryAsset.id).where(
        InventoryAsset.id != asset.id, InventoryAsset.latest['ip'].as_string() == ip,
        InventoryAsset.binding_ended_at.is_(None), InventoryAsset.mac.is_not(None))
    if asset.mac:
        query = query.where(InventoryAsset.mac != asset.mac)
    return session.scalar(query.limit(1)) is not None


def monitoring_ip_in_use(session, ip, except_device_id=None):
    linked = select(InventoryAsset.id).where(
        InventoryAsset.monitoring_device_id == Device.id, InventoryAsset.latest['ip'].as_string() == ip)
    released = linked.where(InventoryAsset.binding_ended_at.is_not(None)).exists()
    active = linked.where(InventoryAsset.binding_ended_at.is_(None)).exists()
    query = select(Device.id).where(
        Device.host == ip, Device.target_scope == 'network',
        ~(Device.identity_blocked.is_(True) & released & ~active))
    if except_device_id is not None:
        query = query.where(Device.id != except_device_id)
    return session.scalar(query.limit(1)) is not None


def identity_problem(session, device):
    assets = session.scalars(select(InventoryAsset).where(
        InventoryAsset.monitoring_device_id == device.id)).all()
    for asset in assets:
        if asset.binding_ended_at:
            return 'BINDING_ENDED'
        if asset.latest.get('conflict') or asset.latest.get('ip_reuse_detected'):
            return 'MAC_IP_CONFLICT'
        if asset.latest.get('ip') != device.host:
            return 'IP_CHANGED'
        if asset.mac and other_mac_binding(session, asset, device.host):
            return 'IP_REUSED'
    return None


def advance_identity(session, device):
    device.identity_revision += 1
    device.identity_changed_at = utcnow()
    device.status = 'unknown'
    device.next_check_at = None
    supersede_availability_incidents(session, device)


def block_identity(session, device, reason):
    if not device.identity_blocked:
        device.identity_blocked = True
        advance_identity(session, device)
        session.add(AuditLog(actor='discovery', action='identity.block', object_type='device',
                            object_id=device.id, detail={'reason':reason, 'revision':device.identity_revision}))


def reconcile_identities(session):
    ids = select(InventoryAsset.monitoring_device_id).where(InventoryAsset.monitoring_device_id.is_not(None))
    for device in session.scalars(select(Device).where(Device.id.in_(ids)).order_by(Device.id).with_for_update()):
        reason = identity_problem(session, device)
        if reason:
            block_identity(session, device, reason)


def probe_allowed(session, device):
    reason = identity_problem(session, device)
    if reason:
        # Re-read under a row lock before changing the revision. A concurrent admin
        # confirmation must never be overwritten by a stale preflight snapshot.
        current = session.scalar(select(Device).where(Device.id == device.id).with_for_update()
                                 .execution_options(populate_existing=True))
        if current is None:
            session.rollback()
            return False
        reason = identity_problem(session, current)
        if reason:
            block_identity(session, current, reason)
        session.commit()
    return not device.identity_blocked
