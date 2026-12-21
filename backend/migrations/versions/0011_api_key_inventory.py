"""Add durable API key inventory and append-only audit events."""

from alembic import op
import sqlalchemy as sa

revision = "0011_api_key_inventory"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "api_keys",
        sa.Column("key_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("owner", sa.String(128), nullable=False),
        sa.Column("purpose", sa.String(256), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rotated_from_key_id", sa.String(64), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index("ix_api_keys_tenant_active", "api_keys", ["tenant_id", "revoked"])
    op.create_index("ix_api_keys_lineage", "api_keys", ["rotated_from_key_id"])

    op.create_table(
        "api_key_audit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("key_id", sa.String(64), nullable=False),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("detail", sa.String(256), nullable=False, server_default=""),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_api_key_audit_tenant_ts", "api_key_audit_events", ["tenant_id", "timestamp"])


def downgrade():
    op.drop_index("ix_api_key_audit_tenant_ts", table_name="api_key_audit_events")
    op.drop_table("api_key_audit_events")
    op.drop_index("ix_api_keys_lineage", table_name="api_keys")
    op.drop_index("ix_api_keys_tenant_active", table_name="api_keys")
    op.drop_table("api_keys")
