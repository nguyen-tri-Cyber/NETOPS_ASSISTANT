"""Deduplicate concurrent open incidents."""
from alembic import op

revision = "0002_open_incident_index"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_open_incident_per_device ON incidents (device_id) WHERE recovered_at IS NULL")


def downgrade():
    op.drop_index("uq_open_incident_per_device", table_name="incidents")
