"""SQLAlchemy engine and session lifecycle."""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass


def database_url() -> str:
    url = os.environ.get("MONITOR_DATABASE_URL", "")
    if not url:
        raise RuntimeError("MONITOR_DATABASE_URL is required")
    return url


def make_engine(url: str | None = None):
    return create_engine(url or database_url(), pool_pre_ping=True)


def make_session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
