"""Add SNMP monitoring without rewriting existing measurements."""
from alembic import op
import sqlalchemy as sa
from services.monitoring.models import SnmpProfile, SnmpSnapshot, SnmpSignal

revision = '0008_snmp'
down_revision = '0007_agent_proposals'
branch_labels = depends_on = None


def upgrade():
    if 'source' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('incidents')}:
        op.add_column('incidents', sa.Column('source', sa.String(80), nullable=False, server_default='availability'))
    op.drop_index('uq_open_incident_per_device', table_name='incidents')
    op.create_index('uq_open_incident_per_device', 'incidents', ['device_id','source'], unique=True,
        postgresql_where=sa.text('recovered_at IS NULL'), sqlite_where=sa.text('recovered_at IS NULL'))
    for model in (SnmpProfile, SnmpSnapshot, SnmpSignal):
        model.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade():
    # Retain additive tables/column and all history for safe rollback/re-upgrade.
    duplicates = op.get_bind().execute(sa.text(
        'SELECT device_id FROM incidents WHERE recovered_at IS NULL GROUP BY device_id HAVING COUNT(*) > 1')).first()
    if duplicates:
        raise RuntimeError('Resolve concurrent open incident streams before rollback; no data was deleted')
    op.drop_index('uq_open_incident_per_device', table_name='incidents')
    op.create_index('uq_open_incident_per_device', 'incidents', ['device_id'], unique=True,
        postgresql_where=sa.text('recovered_at IS NULL'), sqlite_where=sa.text('recovered_at IS NULL'))
