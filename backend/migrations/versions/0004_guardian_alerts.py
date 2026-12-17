"""Persist Guardian delivery history."""

from alembic import op
import sqlalchemy as sa

revision = "0004_guardian_alerts"
down_revision = "0003_evidence_persistence"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "guardian_alerts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("citizen_id", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_guardian_alerts_owner_created", "guardian_alerts", ["citizen_id", "created_at"])


def downgrade():
    op.drop_index("ix_guardian_alerts_owner_created", table_name="guardian_alerts")
    op.drop_table("guardian_alerts")
