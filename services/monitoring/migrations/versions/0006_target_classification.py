"""Add business classification without changing target permission or evidence."""
from alembic import op
import sqlalchemy as sa

revision = '0006_target_classification'
down_revision = '0005_device_scope'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {c['name'] for c in sa.inspect(bind).get_columns('devices')}
    for field in ('target_category', 'target_kind'):
        if field not in columns:
            op.add_column('devices', sa.Column(field, sa.String(24), nullable=True))
    bind.execute(sa.text("""UPDATE devices SET target_kind = CASE service_type
        WHEN 'icmp' THEN 'network_device' WHEN 'http' THEN 'website' WHEN 'https' THEN 'website'
        WHEN 'dns' THEN 'dns' WHEN 'tls' THEN 'tls' ELSE 'other_service' END
        WHERE target_kind IS NULL"""))
    bind.execute(sa.text("""UPDATE devices SET target_category = CASE
        WHEN target_kind IN ('router','switch','firewall','server','vm','network_device')
        THEN 'infrastructure' ELSE 'services' END WHERE target_category IS NULL"""))
    with op.batch_alter_table('devices') as batch:
        batch.alter_column('target_category', existing_type=sa.String(24), nullable=False)
        batch.alter_column('target_kind', existing_type=sa.String(24), nullable=False)
    indexes = {i['name'] for i in sa.inspect(bind).get_indexes('devices')}
    for field in ('target_category', 'target_kind'):
        name = 'ix_devices_' + field
        if name not in indexes:
            op.create_index(name, 'devices', [field])


def downgrade():
    for field in ('target_kind', 'target_category'):
        op.drop_index('ix_devices_' + field, table_name='devices')
        op.drop_column('devices', field)
