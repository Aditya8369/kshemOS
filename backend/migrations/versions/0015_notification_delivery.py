"""Add durable notification delivery queue, lease metadata, and channel preferences."""

from alembic import op
import sqlalchemy as sa

revision = "0015_notification_delivery"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notification_deliveries",
        sa.Column("delivery_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("event_ref", sa.String(128), nullable=False),
        sa.Column("recipient_id", sa.String(128), nullable=False),
        sa.Column("channel", sa.String(24), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("provider_code", sa.String(64), nullable=False, server_default=""),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("failure_reason", sa.String(256), nullable=False, server_default=""),
        sa.Column("retry_history", sa.JSON(), nullable=False),
        sa.Column("lease_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_notif_tenant_idem"),
    )
    op.create_index("ix_notif_tenant_recipient", "notification_deliveries", ["tenant_id", "recipient_id", "status"])
    op.create_index("ix_notif_lease", "notification_deliveries", ["status", "lease_expires_at"])

    op.create_table(
        "notification_channel_preferences",
        sa.Column("recipient_id", sa.String(128), primary_key=True),
        sa.Column("sms", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("email", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("push", sa.Boolean(), nullable=False, server_default=sa.true()),
    )


def downgrade():
    op.drop_table("notification_channel_preferences")
    op.drop_index("ix_notif_lease", table_name="notification_deliveries")
    op.drop_index("ix_notif_tenant_recipient", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
