"""Add tenant-scoped integration credential broker metadata and encrypted envelopes."""
from alembic import op
import sqlalchemy as sa

revision = "0005_integration_credentials"
down_revision = "0004_guardian_alerts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("environment", sa.String(32), nullable=False),
        sa.Column("purpose", sa.String(100), nullable=False),
        sa.Column("calling_service", sa.String(128), nullable=False),
        sa.Column("secret_ref", sa.String(128), nullable=False, unique=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_integration_credentials_tenant_id", "integration_credentials", ["tenant_id"])
    op.create_index("ix_integration_credentials_tenant_status", "integration_credentials", ["tenant_id", "status"])
    op.create_unique_constraint(
        "uq_integration_credential_identity_version", "integration_credentials",
        ["tenant_id", "provider", "environment", "purpose", "version"],
    )
    op.create_table(
        "credential_secret_envelopes",
        sa.Column("secret_ref", sa.String(128), primary_key=True),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "credential_audit_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("credential_id", sa.String(64), nullable=True),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("calling_service", sa.String(128), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("reason_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_credential_audit_tenant_created", "credential_audit_events", ["tenant_id", "created_at"])


def downgrade():
    op.drop_index("ix_credential_audit_tenant_created", table_name="credential_audit_events")
    op.drop_table("credential_audit_events")
    op.drop_table("credential_secret_envelopes")
    op.drop_constraint("uq_integration_credential_identity_version", "integration_credentials", type_="unique")
    op.drop_index("ix_integration_credentials_tenant_status", table_name="integration_credentials")
    op.drop_index("ix_integration_credentials_tenant_id", table_name="integration_credentials")
    op.drop_table("integration_credentials")
