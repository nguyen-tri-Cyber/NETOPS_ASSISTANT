"""Initial V2 persistent entities."""
from alembic import op
from services.monitoring.db import Base
import services.monitoring.models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(op.get_bind())


def downgrade():
    Base.metadata.drop_all(op.get_bind())
