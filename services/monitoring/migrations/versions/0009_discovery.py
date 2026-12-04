"""Add durable discovery evidence without changing monitoring inventory."""
from alembic import op
from services.monitoring.models import DiscoveryScope, DiscoveryJob, InventoryAsset, DiscoveryObservation

revision = '0009_discovery'
down_revision = '0008_snmp'
branch_labels = depends_on = None


def upgrade():
    for model in (DiscoveryScope, DiscoveryJob, InventoryAsset, DiscoveryObservation):
        model.__table__.create(bind=op.get_bind(), checkfirst=True)


def downgrade():
    # Retain additive tables and collected evidence for safe rollback/re-upgrade.
    pass
