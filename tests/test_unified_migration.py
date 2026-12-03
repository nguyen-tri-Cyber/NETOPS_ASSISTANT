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


def test_device_scope_upgrade_preserves_real_legacy_schema_and_history(tmp_path, monkeypatch):
    from sqlalchemy import text
    url = 'sqlite:///' + str(tmp_path / 'pre-scope.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL', url)
    cfg = Config('alembic.ini')
    command.upgrade(cfg, '0004_operations')
    engine = create_engine(url)
    with Session(engine) as session:
        device = Device(name='Existing website', host='public.example', service_type='https', authorized=True)
        session.add(device)
        session.flush()
        did = device.id
        session.add(CheckResult(device_id=did, ok=True, latency_ms=12.5))
        session.commit()
    # 0001 creates current metadata, so reproduce the deployed schema before 0005 explicitly.
    with engine.begin() as connection:
        connection.execute(text('ALTER TABLE devices DROP COLUMN target_scope'))
    assert 'target_scope' not in {c['name'] for c in inspect(engine).get_columns('devices')}
    command.upgrade(cfg, 'head')
    with Session(engine) as session:
        device = session.get(Device, did)
        assert device.target_scope == 'network' and device.authorized
        assert session.scalar(select(CheckResult.latency_ms)) == 12.5
    command.downgrade(cfg, '0004_operations')
    command.upgrade(cfg, 'head')
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(CheckResult)) == 1
    engine.dispose()
