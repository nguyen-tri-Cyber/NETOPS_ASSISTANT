"""Add human approval queue without changing existing records."""
from alembic import op
from services.monitoring.models import AgentProposal

revision='0007_agent_proposals'
down_revision='0006_target_classification'
branch_labels=None
depends_on=None


def upgrade():
    AgentProposal.__table__.create(bind=op.get_bind(),checkfirst=True)


def downgrade():
    op.drop_table('agent_proposals')
