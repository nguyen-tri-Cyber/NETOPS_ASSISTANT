from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine,text,inspect


def test_actual_pre_discovery_schema_upgrade_and_rollback_preserve_evidence(tmp_path,monkeypatch):
    url='sqlite:///'+str(tmp_path/'discovery-migration.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL',url)
    cfg=Config('alembic.ini');command.upgrade(cfg,'0008_snmp')
    engine=create_engine(url)
    names=('discovery_observations','inventory_assets','discovery_jobs','discovery_scopes')
    with engine.begin() as db:
        # 0001 imports current metadata; reconstruct the actual deployed schema.
        for name in names: db.execute(text('DROP TABLE '+name))
        db.execute(text("INSERT INTO devices(id,name,host,service_type,target_category,target_kind,target_scope,path,interval_seconds,timeout_seconds,enabled,authorized,status,created_at) VALUES(1,'keep','127.0.0.1','icmp','infrastructure','switch','network','/',60,2,1,1,'unknown',CURRENT_TIMESTAMP)"))
    command.upgrade(cfg,'head')
    assert set(names)<=set(inspect(engine).get_table_names())
    with engine.begin() as db:
        assert db.execute(text('SELECT name FROM devices')).scalar()=='keep'
        db.execute(text("INSERT INTO discovery_scopes(id,name,cidr,enabled,interval_seconds,settings,created_at) VALUES(1,'test','127.0.0.1/32',0,3600,'{}',CURRENT_TIMESTAMP)"))
        db.execute(text("INSERT INTO inventory_assets(scope_id,identity_key,mac,first_seen_at,last_seen_at,latest) VALUES(1,'mac:00:11:22:33:44:55','00:11:22:33:44:55',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'{}')"))
    command.downgrade(cfg,'0008_snmp');command.upgrade(cfg,'head')
    with engine.connect() as db:
        assert db.execute(text('SELECT COUNT(*) FROM devices')).scalar()==1
        assert db.execute(text('SELECT COUNT(*) FROM inventory_assets')).scalar()==1
    engine.dispose()
