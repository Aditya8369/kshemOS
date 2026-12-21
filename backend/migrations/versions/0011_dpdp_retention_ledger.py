"""Add durable DPDP retention records, legal holds, and erasure tombstones."""

from alembic import op
import sqlalchemy as sa

revision = "0011_dpdp_retention_ledger"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "dpdp_retention_records",
        sa.Column("record_id", sa.String(128), primary_key=True),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ciphertext_pii", sa.Text(), nullable=False),
        sa.Column("dek_b64", sa.Text(), nullable=True),
        sa.Column("erased", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("erasure_receipt_sha256", sa.String(64), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("lease_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_dpdp_retention_status_expires", "dpdp_retention_records", ["status", "expires_at"])
    op.create_index("ix_dpdp_retention_lease", "dpdp_retention_records", ["status", "lease_expires_at"])

    op.create_table(
        "dpdp_legal_holds",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "record_id",
            sa.String(128),
            sa.ForeignKey("dpdp_retention_records.record_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hold_id", sa.String(128), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("record_id", "hold_id", name="uq_dpdp_record_hold"),
    )
    op.create_index("ix_dpdp_legal_holds_active", "dpdp_legal_holds", ["record_id", "active"])

    op.create_table(
        "dpdp_erasure_tombstones",
        sa.Column("record_id", sa.String(128), primary_key=True),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("policy_version", sa.String(32), nullable=False, server_default="dpdp-2023-v1"),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("target_digest_sha256", sa.String(64), nullable=False),
        sa.Column("erasure_receipt_sha256", sa.String(64), nullable=False),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("dpdp_erasure_tombstones")
    op.drop_index("ix_dpdp_legal_holds_active", table_name="dpdp_legal_holds")
    op.drop_table("dpdp_legal_holds")
    op.drop_index("ix_dpdp_retention_lease", table_name="dpdp_retention_records")
    op.drop_index("ix_dpdp_retention_status_expires", table_name="dpdp_retention_records")
    op.drop_table("dpdp_retention_records")
