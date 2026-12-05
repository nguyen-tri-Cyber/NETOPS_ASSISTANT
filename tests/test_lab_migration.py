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
