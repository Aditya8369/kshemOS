"""Persist cross-platform digital identity impersonation cases, profiles, and evidence."""

from alembic import op
import sqlalchemy as sa

revision = "0010_impersonation_cases"
down_revision = "0009_cyberbullying_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "impersonation_cases",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_subject", sa.String(128), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("reference_display_name", sa.String(160), nullable=True),
        sa.Column("reference_username", sa.String(160), nullable=True),
        sa.Column("reference_bio", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="new"),
        sa.Column("platform_report_reference", sa.String(160), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_impersonation_cases_user_created", "impersonation_cases", ["user_subject", "created_at"])

    op.create_table(
        "impersonation_profiles",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("impersonation_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(40), nullable=False),
        sa.Column("profile_url", sa.String(500), nullable=False),
        sa.Column("username", sa.String(160), nullable=True),
        sa.Column("display_name", sa.String(160), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("access_status", sa.String(32), nullable=False, server_default="public"),
        sa.Column("similarity_result", sa.JSON(), nullable=True),
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("risk_level", sa.String(16), nullable=False, server_default="Low"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_impersonation_profiles_case", "impersonation_profiles", ["case_id", "created_at"])

    op.create_table(
        "impersonation_evidence",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("impersonation_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("profile_id", sa.String(64), nullable=True),
        sa.Column("vault_artifact_id", sa.String(64), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("evidence_type", sa.String(40), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_impersonation_evidence_case", "impersonation_evidence", ["case_id", "created_at"])


def downgrade():
    op.drop_index("ix_impersonation_evidence_case", table_name="impersonation_evidence")
    op.drop_table("impersonation_evidence")
    op.drop_index("ix_impersonation_profiles_case", table_name="impersonation_profiles")
    op.drop_table("impersonation_profiles")
    op.drop_index("ix_impersonation_cases_user_created", table_name="impersonation_cases")
    op.drop_table("impersonation_cases")
