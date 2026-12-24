"""Add persistent SLA trackers, deduplicated escalation events, and shift handoff ledger."""

from alembic import op
import sqlalchemy as sa

revision = "0013_sla_escalation"
down_revision = "0012_merge_0011_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "sla_trackers",
        sa.Column("incident_id", sa.String(128), primary_key=True),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("assigned_officer", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("escalation_level", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lease_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index("ix_sla_trackers_officer", "sla_trackers", ["assigned_officer", "acknowledged", "paused"])
    op.create_index("ix_sla_trackers_due", "sla_trackers", ["due_at", "acknowledged", "paused"])

    op.create_table(
        "sla_escalation_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("incident_id", sa.String(128), nullable=False),
        sa.Column("escalation_level", sa.Integer(), nullable=False),
        sa.Column("target_role", sa.String(32), nullable=False),
        sa.Column("assigned_officer", sa.String(128), nullable=False),
        sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("incident_id", "escalation_level", name="uq_sla_incident_level"),
    )
    op.create_index("ix_sla_events_incident", "sla_escalation_events", ["incident_id", "escalated_at"])

    op.create_table(
        "sla_shift_handoffs",
        sa.Column("handoff_id", sa.String(64), primary_key=True),
        sa.Column("outgoing_officer", sa.String(128), nullable=False),
        sa.Column("incoming_officer", sa.String(128), nullable=True),
        sa.Column("open_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("breached_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    op.drop_table("sla_shift_handoffs")
    op.drop_index("ix_sla_events_incident", table_name="sla_escalation_events")
    op.drop_table("sla_escalation_events")
    op.drop_index("ix_sla_trackers_due", table_name="sla_trackers")
    op.drop_index("ix_sla_trackers_officer", table_name="sla_trackers")
    op.drop_table("sla_trackers")
