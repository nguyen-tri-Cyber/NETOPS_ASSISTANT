"""Explicit retention maintenance. Dry-run by default; never removes open incidents."""
import argparse
import json
import time
from datetime import timedelta

from sqlalchemy import delete, func, select

from services.monitoring.db import make_engine, make_session_factory
from services.monitoring.models import AuditLog, CheckResult, DiagnosticResult, Metric, RateCounter, UserSession, utcnow
from services.monitoring.models import SnmpSnapshot


def prune(sessions, *, apply=False, history_days=90, audit_days=365):
    if history_days < 7 or audit_days < 90:
        raise ValueError('Minimum retention: history 7 days, audit 90 days')
    now = utcnow()
    old = now - timedelta(days=history_days)
    rules = [(CheckResult, CheckResult.checked_at < old), (Metric, Metric.measured_at < old),
             (SnmpSnapshot, SnmpSnapshot.measured_at < old),
             (DiagnosticResult, DiagnosticResult.measured_at < old),
             (AuditLog, AuditLog.occurred_at < now - timedelta(days=audit_days)),
             (UserSession, UserSession.expires_at < now), (RateCounter, RateCounter.expires < int(time.time()) - 3600)]
    report = {}
    with sessions() as session:
        for model, condition in rules:
            report[model.__tablename__] = session.scalar(select(func.count()).select_from(model).where(condition))
            if apply:
                session.execute(delete(model).where(condition))
        if apply:
            session.add(AuditLog(actor='retention', action='retention.prune', object_type='maintenance', detail=report))
            session.commit()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--history-days', type=int, default=90)
    parser.add_argument('--audit-days', type=int, default=365)
    args = parser.parse_args()
    print(json.dumps({'apply': args.apply, 'counts': prune(make_session_factory(make_engine()),
        apply=args.apply, history_days=args.history_days, audit_days=args.audit_days)}))
