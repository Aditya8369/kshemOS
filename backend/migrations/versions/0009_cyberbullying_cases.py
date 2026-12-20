"""Persist cyberbullying and digital extortion cases, incidents, and evidence metadata."""

from alembic import op
import sqlalchemy as sa

revision = "0009_cyberbullying_cases"
down_revision = "0008_recovery_journeys"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cyberbullying_cases",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_subject", sa.String(128), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("recovery_journey_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cyberbullying_cases_user_created", "cyberbullying_cases", ["user_subject", "created_at"])

    op.create_table(
        "cyberbullying_incidents",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cyberbullying_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("platform", sa.String(80), nullable=False),
        sa.Column("incident_date", sa.String(32), nullable=True),
        sa.Column("account_handle", sa.String(160), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("ai_classification", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cyberbullying_incidents_case_created", "cyberbullying_incidents", ["case_id", "created_at"])

    op.create_table(
        "cyberbullying_evidence",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cyberbullying_cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("incident_id", sa.String(64), nullable=True),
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
    op.create_index("ix_cyberbullying_evidence_case_created", "cyberbullying_evidence", ["case_id", "created_at"])


def downgrade():
    op.drop_index("ix_cyberbullying_evidence_case_created", table_name="cyberbullying_evidence")
    op.drop_table("cyberbullying_evidence")
    op.drop_index("ix_cyberbullying_incidents_case_created", table_name="cyberbullying_incidents")
    op.drop_table("cyberbullying_incidents")
    op.drop_index("ix_cyberbullying_cases_user_created", table_name="cyberbullying_cases")
    op.drop_table("cyberbullying_cases")
