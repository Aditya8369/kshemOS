"""Persist auditable notification delivery lease recoveries."""

from alembic import op
import sqlalchemy as sa

revision = "0016_notification_delivery_recovery_audit"
down_revision = (
    "0015_bulk_assignment",
    "0015_custody_ledger",
    "0015_drills",
    "0015_evidence_upload_links",
    "0015_feed_health",
    "0015_mule_freeze",
    "0015_notification_delivery",
    "0015_timeline_annotations",
)
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notification_delivery_recovery_audits",
        sa.Column("audit_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("delivery_id", sa.String(64), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("reason", sa.String(256), nullable=False),
        sa.Column("previous_status", sa.String(32), nullable=False),
        sa.Column("new_status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_notif_recovery_audit_tenant_created",
        "notification_delivery_recovery_audits",
        ["tenant_id", "created_at"],
    )


def downgrade():
    op.drop_index(
        "ix_notif_recovery_audit_tenant_created",
        table_name="notification_delivery_recovery_audits",
    )
    op.drop_table("notification_delivery_recovery_audits")
