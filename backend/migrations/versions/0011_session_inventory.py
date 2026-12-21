"""Add durable session inventory, refresh token families, revocation epochs, and audit events."""

from alembic import op
import sqlalchemy as sa

revision = "0011_session_inventory"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "auth_sessions",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("principal_id", sa.String(128), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("token_family_id", sa.String(64), nullable=False),
        sa.Column("revocation_epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("device_label", sa.String(80), nullable=False, server_default="Web Browser"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.String(128), nullable=True),
    )
    op.create_index("ix_auth_sessions_principal_active", "auth_sessions", ["principal_id", "revoked"])
    op.create_index("ix_auth_sessions_family", "auth_sessions", ["token_family_id"])

    op.create_table(
        "refresh_token_families",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("token_family_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("principal_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index("ix_refresh_tokens_family", "refresh_token_families", ["token_family_id", "status"])

    op.create_table(
        "principal_revocation_epochs",
        sa.Column("principal_id", sa.String(128), primary_key=True),
        sa.Column("revocation_epoch", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "session_audit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=True),
        sa.Column("principal_id", sa.String(128), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("severity", sa.String(16), nullable=False, server_default="INFO"),
        sa.Column("detail", sa.String(256), nullable=False, server_default=""),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_session_audit_principal_ts", "session_audit_events", ["principal_id", "timestamp"])


def downgrade():
    op.drop_index("ix_session_audit_principal_ts", table_name="session_audit_events")
    op.drop_table("session_audit_events")
    op.drop_table("principal_revocation_epochs")
    op.drop_index("ix_refresh_tokens_family", table_name="refresh_token_families")
    op.drop_table("refresh_token_families")
    op.drop_index("ix_auth_sessions_family", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_principal_active", table_name="auth_sessions")
    op.drop_table("auth_sessions")
