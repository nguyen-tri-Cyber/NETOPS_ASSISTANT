import asyncio
from contextlib import suppress
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from services.monitoring.db import Base, make_session_factory
from services.monitoring.models import Device, CheckResult, utc_timestamp
from services.monitoring.probe import ProbeResult
from services.monitoring.repository import save_check, next_check_time
from services.monitoring.worker import run_once, claim_due, check_one, run_scheduler


def database():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = make_session_factory(engine)
    return sessions


def test_scheduled_checks_keep_phase_and_record_start_time(monkeypatch):
    sessions = database()
    origin = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    clock = [origin]
    monkeypatch.setattr('services.monitoring.worker.utcnow', lambda: clock[0])
    monkeypatch.setattr('services.monitoring.repository.utcnow', lambda: clock[0])
    async def slow(device):
        clock[0] += timedelta(seconds=7)
        return ProbeResult(True, 7000)
    monkeypatch.setattr('services.monitoring.worker.probe', slow)
    with sessions() as session:
        session.add(Device(name='Slow web', host='127.0.0.1', service_type='https',
                           enabled=True, authorized=True, interval_seconds=60, timeout_seconds=10))
        session.commit()
    for offset in (0, 60, 120):
        clock[0] = origin + timedelta(seconds=offset)
        assert len(asyncio.run(run_once(sessions))) == 1
        with sessions() as session:
            row = session.scalar(select(Device))
            assert utc_timestamp(row.next_check_at) == origin + timedelta(seconds=offset + 60)
    with sessions() as session:
        checks = session.scalars(select(CheckResult).order_by(CheckResult.id)).all()
        assert [utc_timestamp(c.checked_at) for c in checks] == [origin + timedelta(seconds=i) for i in (0, 60, 120)]


def test_manual_check_does_not_postpone_periodic_check(monkeypatch):
    sessions = database()
    now = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    due = now + timedelta(seconds=20)
    monkeypatch.setattr('services.monitoring.repository.utcnow', lambda: now)
    with sessions() as session:
        row = Device(name='Manual', host='127.0.0.1', service_type='https',
                     interval_seconds=60, next_check_at=due)
        session.add(row)
        session.flush()
        save_check(session, row, ProbeResult(True, 1))
        assert utc_timestamp(row.next_check_at) == due


def test_missed_slots_are_skipped_without_changing_phase():
    origin = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    assert next_check_time(origin, 60, origin + timedelta(seconds=135)) == origin + timedelta(seconds=180)
    assert next_check_time(origin, 60, origin + timedelta(seconds=60)) == origin + timedelta(seconds=120)


def test_manual_check_preserves_a_due_target():
    sessions = database()
    with sessions() as session:
        row = Device(name='Due', host='127.0.0.1', service_type='https', interval_seconds=60)
        session.add(row)
        session.flush()
        save_check(session, row, ProbeResult(True, 1))
        assert row.next_check_at is None


def test_previous_lease_cannot_overwrite_a_reset_schedule(monkeypatch):
    sessions = database()
    origin = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr('services.monitoring.worker.utcnow', lambda: origin)
    with sessions() as session:
        session.add(Device(name='Reset', host='127.0.0.1', service_type='https',
                           authorized=True, enabled=True, interval_seconds=60, timeout_seconds=10))
        session.commit()
    claim = claim_due(sessions, 1)[0]
    async def reset_during_probe(device):
        with sessions() as session:
            row = session.get(Device, device.id)
            row.next_check_at = None
            session.commit()
        return ProbeResult(True, 1)
    monkeypatch.setattr('services.monitoring.worker.probe', reset_during_probe)
    asyncio.run(check_one(sessions, claim))
    with sessions() as session:
        assert session.scalar(select(Device)).next_check_at is None


def test_free_slot_runs_next_due_target_while_another_probe_is_pending(monkeypatch):
    sessions = database()
    clock = [datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)]
    monkeypatch.setattr('services.monitoring.worker.utcnow', lambda: clock[0])
    monkeypatch.setattr('services.monitoring.repository.utcnow', lambda: clock[0])
    with sessions() as session:
        for name in ('Slow', 'Fast'):
            session.add(Device(name=name, host='127.0.0.1', service_type='https', authorized=True,
                               enabled=True, interval_seconds=60, timeout_seconds=120))
        session.commit()
    async def scenario():
        slow = asyncio.Event()
        first = asyncio.Event()
        twice = asyncio.Event()
        fast_runs = []
        async def fake_probe(device):
            if device.name == 'Slow':
                await slow.wait()
            else:
                fast_runs.append(clock[0])
                first.set()
                if len(fast_runs) == 2:
                    twice.set()
            return ProbeResult(True, 1)
        monkeypatch.setattr('services.monitoring.worker.probe', fake_probe)
        scheduler = asyncio.create_task(run_scheduler(sessions, 2))
        try:
            await asyncio.wait_for(first.wait(), 2)
            clock[0] += timedelta(seconds=60)
            await asyncio.wait_for(twice.wait(), 2)
            assert not slow.is_set()
            assert (fast_runs[1] - fast_runs[0]).total_seconds() == 60
        finally:
            scheduler.cancel()
            with suppress(asyncio.CancelledError):
                await scheduler
    asyncio.run(scenario())
