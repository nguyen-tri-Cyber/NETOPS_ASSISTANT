"""Persist per-device public website permissions without changing monitoring history."""
from alembic import op
import sqlalchemy as sa

revision = '0005_device_scope'
down_revision = '0004_operations'
branch_labels = None
depends_on = None


def upgrade():
    columns = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('devices')}
    if 'target_scope' not in columns:
        op.add_column('devices', sa.Column('target_scope', sa.String(16),
                                          nullable=False, server_default='network'))


def downgrade():
    op.drop_column('devices', 'target_scope')
