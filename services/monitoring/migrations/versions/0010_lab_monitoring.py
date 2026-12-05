"""Add lab rooms and fence monitoring identities, preserving all existing data."""
from alembic import op
import sqlalchemy as sa
from services.monitoring.models import LabRoom, LabMembership

revision = '0010_lab_monitoring'
down_revision = '0009_discovery'
branch_labels = depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {c['name'] for c in sa.inspect(bind).get_columns('devices')}
    additions = [sa.Column('identity_revision', sa.Integer(), nullable=False, server_default='1'),
                 sa.Column('identity_blocked', sa.Boolean(), nullable=False, server_default=sa.false()),
                 sa.Column('identity_changed_at', sa.DateTime(timezone=True), nullable=True)]
    for column in additions:
        if column.name not in columns:
            op.add_column('devices', column)
    columns = {c['name'] for c in sa.inspect(bind).get_columns('check_results')}
    for column in [sa.Column('target_host', sa.String(253)), sa.Column('identity_revision', sa.Integer())]:
        if column.name not in columns:
            op.add_column('check_results', column)
    for model in (LabRoom, LabMembership):
        model.__table__.create(bind=bind, checkfirst=True)


def downgrade():
    # Additive rollback: retain room assignments, identity fences and measurement history.
    pass
