import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_actual_0009_upgrade_and_rollback_preserve_existing_records(tmp_path,monkeypatch):
    url='sqlite:///'+str(tmp_path/'lab-migration.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL',url)
    cfg=Config('alembic.ini')
    command.upgrade(cfg,'0009_discovery')
    engine=create_engine(url)
    with engine.begin() as db:
        for name in ('lab_memberships','lab_rooms'):
            db.execute(text('DROP TABLE '+name))
        for name in ('identity_changed_at','identity_blocked','identity_revision'):
            db.execute(text('ALTER TABLE devices DROP COLUMN '+name))
        for name in ('target_host','identity_revision'):
            db.execute(text('ALTER TABLE check_results DROP COLUMN '+name))
        db.execute(text("INSERT INTO devices(id,name,host,service_type,target_category,target_kind,target_scope,path,interval_seconds,timeout_seconds,enabled,authorized,status,created_at) VALUES(1,'keep','127.0.0.1','icmp','infrastructure','network_device','network','/',60,2,1,1,'online',CURRENT_TIMESTAMP)"))
        db.execute(text("INSERT INTO check_results(device_id,checked_at,ok) VALUES(1,CURRENT_TIMESTAMP,1)"))
    command.upgrade(cfg,'head')
    assert {'lab_rooms','lab_memberships'}<=set(inspect(engine).get_table_names())
    with engine.begin() as db:
        assert db.execute(text('SELECT name,identity_revision,identity_blocked FROM devices')).one()==('keep',1,False)
        assert db.execute(text('SELECT count(*) FROM check_results')).scalar()==1
        db.execute(text("INSERT INTO lab_rooms(name,location,expected_count,port_indexes,uplink_indexes,archived,revision,created_at) VALUES('Lab','',40,'[]','[]',0,1,CURRENT_TIMESTAMP)"))
    command.downgrade(cfg,'0009_discovery')
    command.upgrade(cfg,'head')
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM lab_rooms')).scalar()==1
        assert db.execute(text('SELECT count(*) FROM check_results')).scalar()==1
    engine.dispose()


def test_identity_migration_preserves_checks_and_classifies_open_incidents(tmp_path, monkeypatch):
    url = 'sqlite:///' + str(tmp_path / 'identity-migration.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL', url)
    cfg = Config('alembic.ini')
    command.upgrade(cfg, '0010_lab_monitoring')
    engine = create_engine(url)
    with engine.begin() as db:
        db.execute(text('DROP INDEX uq_open_incident_per_device'))
        db.execute(text('ALTER TABLE incidents DROP COLUMN identity_revision'))
        db.execute(text('ALTER TABLE incidents DROP COLUMN superseded_at'))
        db.execute(text('ALTER TABLE inventory_assets DROP COLUMN binding_ended_at'))
        db.execute(text('CREATE UNIQUE INDEX uq_open_incident_per_device ON incidents (device_id, source) '
                        'WHERE recovered_at IS NULL'))
        for device_id, current, measured in [(1, 2, 2), (2, 3, 2), (3, 1, None)]:
            row = {'id': device_id, 'host': f'127.0.0.{device_id}', 'name': f'target-{device_id}',
                   'current': current, 'measured': measured, 'at': '2026-01-02 12:00:00'}
            db.execute(text("""
                INSERT INTO devices(id,name,host,service_type,target_category,target_kind,target_scope,path,
                    interval_seconds,timeout_seconds,enabled,authorized,status,identity_revision,created_at)
                VALUES(:id,:name,:host,'icmp','infrastructure','network_device','network','/',
                    60,2,true,true,'offline',:current,:at)
            """), row)
            db.execute(text("""
                INSERT INTO check_results(device_id,checked_at,ok,target_host,identity_revision)
                VALUES(:id,:at,false,:host,:measured)
            """), row)
            db.execute(text("""
                INSERT INTO incidents(id,device_id,source,opened_at,severity,failure_count,recovery_count,summary)
                VALUES(:id,:id,'availability',:at,'warning',3,0,'measured failure')
            """), row)
            db.execute(text("""
                INSERT INTO notifications(incident_id,event,channel,status,attempts,created_at,deliveries)
                VALUES(:id,'opened','telegram','pending',0,:at,'{}')
            """), row)
    command.upgrade(cfg, 'head')
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM check_results')).scalar_one() == 3
        assert db.execute(text('SELECT status FROM devices ORDER BY id')).scalars().all() == [
            'offline', 'unknown', 'unknown']
        assert db.execute(text("""
            SELECT identity_revision, superseded_at IS NOT NULL, recovered_at IS NOT NULL
            FROM incidents ORDER BY id
        """)).all() == [(2, 0, 0), (2, 1, 0), (None, 1, 0)]
        assert db.execute(text('SELECT status FROM notifications ORDER BY incident_id')).scalars().all() == [
            'pending', 'cancelled', 'cancelled']
    with pytest.raises(RuntimeError, match='pre-upgrade backup'):
        command.downgrade(cfg, '0010_lab_monitoring')
    engine.dispose()
