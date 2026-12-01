"""Persistent browser sessions and sourced on-demand diagnostics; preserve monitoring tables."""
from alembic import op
from services.monitoring.models import UserSession, DiagnosticResult

revision = '0003_unified_product'
down_revision = '0002_open_incident_index'
branch_labels = None
depends_on = None


def upgrade():
    for table in (UserSession.__table__, DiagnosticResult.__table__):
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (DiagnosticResult.__table__, UserSession.__table__):
        table.drop(op.get_bind(), checkfirst=True)
