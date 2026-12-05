"""Standalone scheduler. No LLM dependency or Docker socket."""
import asyncio
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from sqlalchemy import or_, select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import Device, utcnow, utc_timestamp
from services.monitoring.probe import probe
from services.monitoring.repository import save_check
from services.monitoring.snmp_service import claim_snmp_due, poll_snmp
from services.monitoring.discovery_worker import claim_discovery, run_discovery
from services.monitoring.identity_guard import probe_allowed

logger = logging.getLogger("netops.monitor")


@dataclass(frozen=True)
class CheckClaim:
    device_id: int
    scheduled_at: datetime
    lease_until: datetime
    identity_revision: int | None = None


def claim_due(sessions, limit: int):
    """Lease due devices using PostgreSQL row locks; safe with multiple workers."""
    now = utcnow()
    with sessions() as session:
        devices = session.scalars(
            select(Device).where(Device.enabled.is_(True), Device.authorized.is_(True), Device.identity_blocked.is_(False),
                                 or_(Device.next_check_at.is_(None), Device.next_check_at <= now))
            .order_by(Device.next_check_at.asc().nullsfirst(), Device.id).limit(limit).with_for_update(skip_locked=True)
        ).all()
        claims = []
        for device in devices:
            lease_until = now + timedelta(seconds=max(device.timeout_seconds + 10, 30))
            claims.append(CheckClaim(device.id, utc_timestamp(device.next_check_at) or now, lease_until, device.identity_revision))
            device.next_check_at = lease_until
        session.commit()
        return claims


async def check_one(sessions, claim: CheckClaim):
    with sessions() as session:
        device = session.get(Device, claim.device_id)
        if not device or not device.enabled or not device.authorized:
            return None
        if claim.identity_revision is not None and device.identity_revision != claim.identity_revision:
            return None
        if not probe_allowed(session, device):
            return None
        started = utcnow()
        result = await probe(device)
        if result.error_code == "TARGET_REJECTED":
            logger.warning("Device %s target rejected: %s", claim.device_id, result.detail)
        check = save_check(session, device, result, started_at=started,
                           scheduled_at=claim.scheduled_at, lease_until=claim.lease_until)
        return check.id if check else None


async def run_once(sessions, concurrency: int = 8):
    claims = await asyncio.to_thread(claim_due, sessions, concurrency)
    results = await asyncio.gather(*(check_one(sessions, claim) for claim in claims), return_exceptions=True)
    for claim, result in zip(claims, results):
        if isinstance(result, Exception):
            logger.error("Check failed for device %s: %s", claim.device_id, result)
    return results


async def run_forever():
    engine = make_engine()
    sessions = make_session_factory(engine)
    concurrency = int(os.getenv("MONITOR_CONCURRENCY", "8"))
    if not 1 <= concurrency <= 64:
        raise ValueError("MONITOR_CONCURRENCY must be 1..64")
    await run_scheduler(sessions, concurrency)


async def run_scheduler(sessions, concurrency: int):
    """Refill free slots without waiting for the slowest target in a batch."""
    pending = {}
    snmp_pending = {}
    discovery_pending = {}
    snmp_concurrency = int(os.getenv('SNMP_CONCURRENCY', '2'))
    if not 1 <= snmp_concurrency <= 16:
        raise ValueError('SNMP_CONCURRENCY must be 1..16')
    try:
        while True:
            if not discovery_pending:
                discovery_claim = await asyncio.to_thread(claim_discovery, sessions)
                if discovery_claim:
                    discovery_pending[asyncio.create_task(run_discovery(sessions, discovery_claim))] = discovery_claim[0]
            snmp_capacity = snmp_concurrency - len(snmp_pending)
            if snmp_capacity:
                for claim in await asyncio.to_thread(claim_snmp_due, sessions, snmp_capacity):
                    snmp_pending[asyncio.create_task(poll_snmp(sessions, claim))] = claim[0]
            capacity = concurrency - len(pending)
            if capacity:
                claims = await asyncio.to_thread(claim_due, sessions, capacity)
                for claim in claims:
                    pending[asyncio.create_task(check_one(sessions, claim))] = claim.device_id
            if not pending and not snmp_pending and not discovery_pending:
                await asyncio.sleep(1)
                continue
            done, _ = await asyncio.wait(set(pending) | set(snmp_pending) | set(discovery_pending), timeout=1, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                device_id = pending.pop(task) if task in pending else snmp_pending.pop(task) if task in snmp_pending else discovery_pending.pop(task)
                if task.exception() is not None:
                    logger.error("Check failed for device %s (%s)", device_id, type(task.exception()).__name__)
    finally:
        for task in set(pending) | set(snmp_pending) | set(discovery_pending):
            task.cancel()
        await asyncio.gather(*pending, *snmp_pending, *discovery_pending, return_exceptions=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())
