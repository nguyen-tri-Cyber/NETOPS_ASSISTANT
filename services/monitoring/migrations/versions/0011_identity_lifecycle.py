"""Isolate availability incidents by identity and persist retired IP–MAC bindings."""
from alembic import op
import sqlalchemy as sa

revision = '0011_identity_lifecycle'
down_revision = '0010_lab_monitoring'
branch_labels = depends_on = None

INDEX = 'uq_open_incident_per_device'


def install_open_index(predicate):
    op.drop_index(INDEX, table_name='incidents')
    op.create_index(INDEX, 'incidents', ['device_id', 'source'], unique=True,
                    postgresql_where=sa.text(predicate), sqlite_where=sa.text(predicate))


def upgrade():
    inspector = sa.inspect(op.get_bind())
    additions = {
        'inventory_assets': [sa.Column('binding_ended_at', sa.DateTime(timezone=True))],
        'incidents': [sa.Column('identity_revision', sa.Integer()),
                      sa.Column('superseded_at', sa.DateTime(timezone=True))],
    }
    for table, columns in additions.items():
        existing = {column['name'] for column in inspector.get_columns(table)}
        for column in columns:
            if column.name not in existing:
                op.add_column(table, column)

    # Only an attributable opening measurement can link an old incident to a revision.
    op.execute("""
        UPDATE incidents
        SET identity_revision = (
            SELECT min(c.identity_revision) FROM check_results AS c
            WHERE c.device_id = incidents.device_id AND c.checked_at = incidents.opened_at
              AND NOT c.ok
            HAVING count(*) = count(c.identity_revision) AND min(c.identity_revision) = max(c.identity_revision)
        )
        WHERE source = 'availability' AND identity_revision IS NULL AND superseded_at IS NULL
    """)
    op.execute("""
        UPDATE incidents SET superseded_at = CURRENT_TIMESTAMP
        WHERE source = 'availability' AND recovered_at IS NULL AND superseded_at IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM devices AS d
              WHERE d.id = incidents.device_id AND NOT d.identity_blocked
                AND d.identity_revision = incidents.identity_revision
          )
    """)
    op.execute("""
        UPDATE notifications SET status = 'cancelled', next_attempt_at = NULL
        WHERE status IN ('pending', 'failed') AND incident_id IN (
            SELECT id FROM incidents WHERE superseded_at IS NOT NULL
        )
    """)
    op.execute("""
        UPDATE devices SET status = 'unknown'
        WHERE status <> 'unknown' AND (
            identity_blocked OR NOT EXISTS (
                SELECT 1 FROM check_results AS c
                WHERE c.device_id = devices.id AND c.identity_revision = devices.identity_revision
                  AND c.target_host = devices.host
                  AND (devices.identity_changed_at IS NULL OR c.checked_at >= devices.identity_changed_at)
            )
        )
    """)
    install_open_index('recovered_at IS NULL AND superseded_at IS NULL')


def downgrade():
    bind = op.get_bind()
    for table, column in (('incidents', 'superseded_at'), ('inventory_assets', 'binding_ended_at')):
        if bind.execute(sa.text(f'SELECT 1 FROM {table} WHERE {column} IS NOT NULL LIMIT 1')).first():
            raise RuntimeError('Rollback requires restoring the pre-upgrade backup to preserve identity semantics')
    install_open_index('recovered_at IS NULL')
