"""Shared rate counters and notification delivery state; preserve existing rows."""
from alembic import op
import sqlalchemy as sa

revision = '0004_operations'
down_revision = '0003_unified_product'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    for name, columns in [
        ('rate_counters', [sa.Column('key', sa.String(64), primary_key=True),
                           sa.Column('hits', sa.Integer(), nullable=False), sa.Column('expires', sa.Integer(), nullable=False)]),
        ('runtime_settings', [sa.Column('key', sa.String(80), primary_key=True),
                              sa.Column('value', sa.JSON(), nullable=False)]),
    ]:
        if not sa.inspect(bind).has_table(name):
            op.create_table(name, *columns)
    existing = {c['name'] for c in sa.inspect(bind).get_columns('notifications')}
    if 'next_attempt_at' not in existing:
        op.add_column('notifications', sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True))
    if 'deliveries' not in existing:
        op.add_column('notifications', sa.Column('deliveries', sa.JSON(), nullable=False, server_default='{}'))
    for table, index, column in [('notifications', 'ix_notifications_next_attempt_at', 'next_attempt_at'),
                                  ('rate_counters', 'ix_rate_counters_expires', 'expires')]:
        if index not in {i['name'] for i in sa.inspect(bind).get_indexes(table)}:
            op.create_index(index, table, [column])


def downgrade():
    op.drop_index('ix_notifications_next_attempt_at', table_name='notifications')
    op.drop_column('notifications', 'next_attempt_at')
    op.drop_column('notifications', 'deliveries')
    op.drop_table('runtime_settings')
    op.drop_table('rate_counters')
