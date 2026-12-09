"""Bound provider calls without storing prompts or credentials."""

from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import sqlite3
from threading import BoundedSemaphore
import time

from fastapi import HTTPException


def limit_error(code, message, *, retry_after=None, status=429):
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
    return HTTPException(status, {"code": code, "message": message}, headers=headers)


def read_limit(name, default, minimum, maximum):
    try:
        value = int(os.environ.get(name, default))
        if minimum <= value <= maximum:
            return value
    except ValueError:
        pass
    raise limit_error("LLM_LIMIT_CONFIG", f"Cấu hình {name} không hợp lệ.", status=503)


@lru_cache(maxsize=8)
def provider_slots(concurrency):
    return BoundedSemaphore(concurrency)


@dataclass(frozen=True)
class ProviderBudget:
    database: Path
    per_minute: int
    per_day: int
    timeout: int
    concurrency: int

    @classmethod
    def from_env(cls):
        return cls(
            Path(os.getenv("LLM_BUDGET_DB", "data/llm-usage.sqlite3")),
            read_limit("LLM_PROVIDER_RATE_PER_MINUTE", 12, 1, 600),
            read_limit("LLM_PROVIDER_DAILY_BUDGET", 250, 0, 100_000),
            read_limit("LLM_PROVIDER_TIMEOUT_SECONDS", 30, 1, 30),
            read_limit("LLM_PROVIDER_CONCURRENCY", 2, 1, 8),
        )

    def reserve_attempt(self):
        try:
            with closing(sqlite3.connect(self.database, timeout=1)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("""
                    CREATE TABLE IF NOT EXISTS provider_budget (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        minute INTEGER, minute_count INTEGER, day INTEGER, day_count INTEGER
                    )
                """)
                now = int(time.time())
                minute, day = now // 60, now // 86400
                row = db.execute(
                    "SELECT minute, minute_count, day, day_count FROM provider_budget WHERE id = 1"
                ).fetchone()
                minute_count = day_count = 0
                if row:
                    prev_minute, prev_minute_count, prev_day, prev_day_count = row
                    if prev_minute >= minute:
                        minute, minute_count = prev_minute, prev_minute_count
                    if prev_day >= day:
                        day, day_count = prev_day, prev_day_count
                if day_count >= self.per_day:
                    raise limit_error("LLM_DAILY_BUDGET", "Đã hết ngân sách lượt gọi AI hôm nay.",
                                      retry_after=(day + 1) * 86400 - now)
                if minute_count >= self.per_minute:
                    raise limit_error("LLM_RATE_LIMIT", "Đã đạt giới hạn lượt gọi AI trong phút.",
                                      retry_after=(minute + 1) * 60 - now)
                db.execute("""
                    INSERT INTO provider_budget VALUES (1, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET minute=excluded.minute, minute_count=excluded.minute_count,
                        day=excluded.day, day_count=excluded.day_count
                """, (minute, minute_count + 1, day, day_count + 1))
        except sqlite3.Error as exc:
            raise limit_error("LLM_BUDGET_UNAVAILABLE", "Tạm thời không đọc được bộ đếm AI.",
                              status=503) from exc
