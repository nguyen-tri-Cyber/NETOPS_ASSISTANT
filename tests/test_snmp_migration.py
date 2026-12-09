from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text, inspect


def test_snmp_upgrade_from_legacy_incident_schema_preserves_history(tmp_path,monkeypatch):
    url='sqlite:///'+str(tmp_path/'legacy-snmp.db')
    monkeypatch.setenv('MONITOR_DATABASE_URL',url)
    cfg=Config('alembic.ini')
    command.upgrade(cfg,'0007_agent_proposals')
    engine=create_engine(url)
    # Initial migration imports current metadata: reconstruct the actual old schema.
    with engine.begin() as db:
        for table in ('snmp_signals','snmp_snapshots','snmp_profiles'):
            db.execute(text('DROP TABLE '+table))
        db.execute(text('DROP INDEX uq_open_incident_per_device'))
        db.execute(text('ALTER TABLE incidents DROP COLUMN source'))
        db.execute(text('CREATE UNIQUE INDEX uq_open_incident_per_device ON incidents(device_id) WHERE recovered_at IS NULL'))
        db.execute(text("INSERT INTO devices(id,name,host,service_type,target_category,target_kind,target_scope,path,interval_seconds,timeout_seconds,enabled,authorized,status,created_at) VALUES(1,'legacy','127.0.0.1','icmp','infrastructure','switch','network','/',60,2,1,1,'unknown',CURRENT_TIMESTAMP)"))
        db.execute(text("INSERT INTO incidents(device_id,opened_at,severity,failure_count,recovery_count,summary) VALUES(1,CURRENT_TIMESTAMP,'warning',3,0,'preserve this')"))
    command.upgrade(cfg,'0008_snmp')
    with engine.connect() as db:
        assert db.execute(text('SELECT source,summary FROM incidents')).one()==('availability','preserve this')
    assert {'snmp_profiles','snmp_snapshots','snmp_signals'}<=set(inspect(engine).get_table_names())
    command.downgrade(cfg,'0007_agent_proposals')
    command.upgrade(cfg,'0008_snmp')
    with engine.connect() as db:
        assert db.execute(text('SELECT count(*) FROM incidents')).scalar()==1
    engine.dispose()
