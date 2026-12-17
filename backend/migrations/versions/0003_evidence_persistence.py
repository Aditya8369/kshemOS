"""Add durable evidence records, content-addressed blobs, and custody events.

Revision ID: 0003_evidence_persistence
Revises: 0002_sync_operations
Create Date: 2026-12-06
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_evidence_persistence"
down_revision = "0002_sync_operations"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_blobs",
        sa.Column("sha256", sa.String(length=64), primary_key=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("storage_key", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("storage_key", name="uq_evidence_blobs_storage_key"),
    )

    op.create_table(
        "evidence_records",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("case_id", sa.String(length=64), nullable=False),
        sa.Column("incident_id", sa.String(length=64), nullable=True),
        sa.Column(
            "blob_sha256",
            sa.String(length=64),
            sa.ForeignKey("evidence_blobs.sha256", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "evidence_type", sa.String(length=64), nullable=False, server_default="document"
        ),
        sa.Column("category", sa.String(length=64), nullable=False, server_default="other"),
        sa.Column(
            "source", sa.String(length=64), nullable=False, server_default="citizen_report"
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column(
            "mime_type",
            sa.String(length=128),
            nullable=False,
            server_default="application/octet-stream",
        ),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "content_encoding", sa.String(length=16), nullable=False, server_default="bytes"
        ),
        sa.Column("ingested_by", sa.String(length=128), nullable=False),
        sa.Column(
            "officer_name",
            sa.String(length=256),
            nullable=False,
            server_default="Officer Ingest",
        ),
        sa.Column("ingested_at", sa.BigInteger(), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("retention_until", sa.BigInteger(), nullable=False),
        sa.Column(
            "legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("legal_hold_reason", sa.Text(), nullable=True),
        sa.Column(
            "custodial_status", sa.String(length=64), nullable=False, server_default="vaulted"
        ),
        sa.Column("rfc3161_token", sa.JSON(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "sha256_hash = blob_sha256",
            name="ck_evidence_records_sha256_match",
        ),
    )

    op.create_index("ix_evidence_records_case_id", "evidence_records", ["case_id"])
    op.create_index(
        "ix_evidence_records_incident_id", "evidence_records", ["incident_id"]
    )
    op.create_index(
        "ix_evidence_records_blob_sha256", "evidence_records", ["blob_sha256"]
    )
    op.create_index("ix_evidence_records_category", "evidence_records", ["category"])
    op.create_index(
        "ix_evidence_records_ingested_at", "evidence_records", ["ingested_at"]
    )

    op.create_table(
        "evidence_custody_events",
        sa.Column(
            "id",
            sa.Integer().with_variant(sa.BigInteger(), "postgresql"),
            primary_key=True,
            autoincrement=True,
        ),
        sa.Column("log_id", sa.String(length=64), nullable=False),
        sa.Column(
            "evidence_id",
            sa.String(length=64),
            sa.ForeignKey("evidence_records.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("officer_badge_id", sa.String(length=128), nullable=False),
        sa.Column("officer_name", sa.String(length=256), nullable=False),
        sa.Column("timestamp", sa.BigInteger(), nullable=False),
        sa.Column("client_ip", sa.String(length=64), nullable=False),
        sa.Column("user_agent", sa.String(length=256), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("integrity_hash", sa.String(length=64), nullable=False),
        sa.Column("previous_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("log_id", name="uq_evidence_custody_log_id"),
        sa.UniqueConstraint(
            "evidence_id",
            "sequence_number",
            name="uq_evidence_custody_evidence_seq",
        ),
    )

    op.create_index(
        "ix_evidence_custody_evidence_seq",
        "evidence_custody_events",
        ["evidence_id", "sequence_number"],
    )
    op.create_index(
        "ix_evidence_custody_timestamp",
        "evidence_custody_events",
        ["timestamp"],
    )


def downgrade():
    op.drop_index(
        "ix_evidence_custody_timestamp",
        table_name="evidence_custody_events",
    )
    op.drop_index(
        "ix_evidence_custody_evidence_seq",
        table_name="evidence_custody_events",
    )
    op.drop_table("evidence_custody_events")

    op.drop_index("ix_evidence_records_ingested_at", table_name="evidence_records")
    op.drop_index("ix_evidence_records_category", table_name="evidence_records")
    op.drop_index("ix_evidence_records_blob_sha256", table_name="evidence_records")
    op.drop_index("ix_evidence_records_incident_id", table_name="evidence_records")
    op.drop_index("ix_evidence_records_case_id", table_name="evidence_records")
    op.drop_table("evidence_records")

    op.drop_table("evidence_blobs")
