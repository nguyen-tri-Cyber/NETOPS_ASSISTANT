from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select, func
from sqlalchemy.orm import Session
from services.monitoring.db import Base
from services.monitoring.models import Device, CheckResult


def test_upgrade_preserves_existing_monitoring_history(tmp_path,monkeypatch):
    url='sqlite:///'+str(tmp_path/'existing.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL',url)
    engine=create_engine(url)
    original=[t for t in Base.metadata.sorted_tables if t.name not in ('user_sessions','diagnostic_results')]
    Base.metadata.create_all(engine,tables=original)
    with Session(engine) as session:
        d=Device(name='Existing device',host='127.0.0.1',service_type='http',authorized=True)
        session.add(d);session.flush()
        session.add(CheckResult(device_id=d.id,ok=True,latency_ms=1.25));session.commit()
    cfg=Config('alembic.ini')
    command.stamp(cfg,'0002_open_incident_index')
    command.upgrade(cfg,'head')
    assert {'user_sessions','diagnostic_results'}<=set(inspect(engine).get_table_names())
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Device))==1
        assert session.scalar(select(CheckResult.latency_ms))==1.25
    engine.dispose()
