"""Add persistent evidence export redaction profiles and export receipt ledger."""

from alembic import op
import sqlalchemy as sa

revision = "0013_export_redaction"
down_revision = "0012_merge_0011_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "redaction_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("tenant_id", sa.String(128), nullable=False, server_default="global"),
        sa.Column("profile_id", sa.String(64), nullable=False),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("version_num", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("purpose", sa.String(256), nullable=False),
        sa.Column("remove_fields", sa.JSON(), nullable=False),
        sa.Column("mask_fields", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "profile_id", "version_num", name="uq_redaction_profile_ver"),
    )
    op.create_index("ix_redaction_profiles_lookup", "redaction_profiles", ["tenant_id", "profile_id", "version_num"])

    op.create_table(
        "redaction_export_receipts",
        sa.Column("export_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False, server_default="global"),
        sa.Column("profile_id", sa.String(64), nullable=False),
        sa.Column("profile_version", sa.String(32), nullable=False),
        sa.Column("file_format", sa.String(16), nullable=False),
        sa.Column("removed_fields", sa.JSON(), nullable=False),
        sa.Column("masked_fields", sa.JSON(), nullable=False),
        sa.Column("output_sha256", sa.String(64), nullable=False),
        sa.Column("generated_by", sa.String(128), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_redaction_receipts_tenant_ts", "redaction_export_receipts", ["tenant_id", "generated_at"])


def downgrade():
    op.drop_index("ix_redaction_receipts_tenant_ts", table_name="redaction_export_receipts")
    op.drop_table("redaction_export_receipts")
    op.drop_index("ix_redaction_profiles_lookup", table_name="redaction_profiles")
    op.drop_table("redaction_profiles")
