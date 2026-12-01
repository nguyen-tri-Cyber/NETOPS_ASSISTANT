"""Standalone scheduler. No LLM dependency or Docker socket."""
import asyncio
import logging
import os
from datetime import timedelta
from sqlalchemy import or_, select
from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import Device, utcnow
from services.monitoring.probe import probe
from services.monitoring.repository import save_check

logger = logging.getLogger("netops.monitor")


def claim_due(sessions, limit: int):
    """Lease due devices using PostgreSQL row locks; safe with multiple workers."""
    now = utcnow()
    with sessions() as session:
        devices = session.scalars(
            select(Device).where(Device.enabled.is_(True), Device.authorized.is_(True),
                                 or_(Device.next_check_at.is_(None), Device.next_check_at <= now))
            .order_by(Device.id).limit(limit).with_for_update(skip_locked=True)
        ).all()
        ids = [d.id for d in devices]
        for device in devices:
            device.next_check_at = now + timedelta(seconds=max(device.timeout_seconds + 10, 30))
        session.commit()
        return ids


async def check_one(sessions, device_id: int):
    with sessions() as session:
        device = session.get(Device, device_id)
        if not device or not device.enabled or not device.authorized:
            return None
        result = await probe(device)
        if result.error_code == "TARGET_REJECTED":
            logger.warning("Device %s target rejected; disabling to avoid repeated attempts", device_id)
            device.enabled = False
            session.commit()
            return None
        check = save_check(session, device, result)
        return check.id


async def run_once(sessions, concurrency: int = 8):
    ids = await asyncio.to_thread(claim_due, sessions, concurrency)
    results = await asyncio.gather(*(check_one(sessions, did) for did in ids), return_exceptions=True)
    for did, result in zip(ids, results):
        if isinstance(result, Exception):
            logger.exception("Check failed for device %s: %s", did, result)
    return results


async def run_forever():
    engine = make_engine()
    sessions = make_session_factory(engine)
    concurrency = int(os.getenv("MONITOR_CONCURRENCY", "8"))
    if not 1 <= concurrency <= 64:
        raise ValueError("MONITOR_CONCURRENCY must be 1..64")
    while True:
        await run_once(sessions, concurrency)
        await asyncio.sleep(2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())
