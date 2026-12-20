"""Persist cybercrime victim recovery journeys, actions, and follow-up notes."""

from alembic import op
import sqlalchemy as sa

revision = "0008_recovery_journeys"
down_revision = "0007_url_analyses"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "recovery_journeys",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_subject", sa.String(128), nullable=False),
        sa.Column("incident_category", sa.String(64), nullable=False),
        sa.Column("incident_date", sa.String(32), nullable=True),
        sa.Column("financial_loss_occurred", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("account_or_device_compromised", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("official_complaint_submitted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("complaint_reference_number", sa.String(120), nullable=True),
        sa.Column("follow_up_date", sa.String(32), nullable=True),
        sa.Column("summary_note", sa.String(500), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recovery_journeys_user_created", "recovery_journeys", ["user_subject", "created_at"])

    op.create_table(
        "recovery_actions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "journey_id",
            sa.String(64),
            sa.ForeignKey("recovery_journeys.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_key", sa.String(64), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("official_resource_label", sa.String(160), nullable=True),
        sa.Column("official_resource_url", sa.String(300), nullable=True),
        sa.Column("kshemos_view_key", sa.String(80), nullable=True),
        sa.Column("kshemos_tool_label", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_recovery_actions_journey_order", "recovery_actions", ["journey_id", "sort_order"])

    op.create_table(
        "recovery_notes",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "journey_id",
            sa.String(64),
            sa.ForeignKey("recovery_journeys.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("note_text", sa.String(1000), nullable=False),
        sa.Column("follow_up_date", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_recovery_notes_journey_created", "recovery_notes", ["journey_id", "created_at"])


def downgrade():
    op.drop_index("ix_recovery_notes_journey_created", table_name="recovery_notes")
    op.drop_table("recovery_notes")
    op.drop_index("ix_recovery_actions_journey_order", table_name="recovery_actions")
    op.drop_table("recovery_actions")
    op.drop_index("ix_recovery_journeys_user_created", table_name="recovery_journeys")
    op.drop_table("recovery_journeys")
