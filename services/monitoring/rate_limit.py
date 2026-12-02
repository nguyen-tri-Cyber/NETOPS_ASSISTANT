"""Atomic fixed-window counters shared by every API process using the database."""
import hashlib
import time

from fastapi import HTTPException
from sqlalchemy import case, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from services.monitoring.models import RateCounter


def consume(sessions, key: str, limit: int):
    if not 1 <= limit <= 10000:
        raise HTTPException(503, 'Invalid rate limit configuration')
    now = int(time.time())
    expires = (now // 60 + 1) * 60
    digest = hashlib.sha256(key.encode()).hexdigest()
    with sessions() as session:
        dialect = session.bind.dialect.name
        insert = {'postgresql': pg_insert, 'sqlite': sqlite_insert}.get(dialect)
        if insert is None:
            raise HTTPException(503, 'Unsupported rate limit database')
        expired = RateCounter.expires <= now
        stmt = insert(RateCounter).values(key=digest, hits=1, expires=expires)
        stmt = stmt.on_conflict_do_update(
            index_elements=[RateCounter.key],
            set_={'hits': case((expired, 1), else_=RateCounter.hits + 1),
                  'expires': case((expired, expires), else_=RateCounter.expires)},
            where=or_(expired, RateCounter.hits < limit),
        ).returning(RateCounter.hits)
        accepted = session.scalar(stmt)
        session.commit()
    if accepted is None:
        raise HTTPException(429, 'Rate limit exceeded', headers={'Retry-After': str(expires - now)})
