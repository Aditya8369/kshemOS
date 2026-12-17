"""Persist privacy-preserving threat intelligence indicators."""

from alembic import op
import sqlalchemy as sa

revision = "0005_threat_intelligence"
down_revision = "0004_guardian_alerts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "threat_indicators",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("indicator_type", sa.String(16), nullable=False),
        sa.Column("value_hash", sa.String(64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("verification_status", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("publisher", sa.String(64), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("revoked_at", sa.BigInteger(), nullable=True),
        sa.UniqueConstraint(
            "fingerprint",
            name="uq_threat_indicators_fingerprint",
        ),
    )
    op.create_index(
        "ix_threat_indicators_status_expiry",
        "threat_indicators",
        ["status", "expires_at"],
    )
    op.create_index(
        "ix_threat_indicators_verification",
        "threat_indicators",
        ["verification_status"],
    )


def downgrade():
    op.drop_index(
        "ix_threat_indicators_verification",
        table_name="threat_indicators",
    )
    op.drop_index(
        "ix_threat_indicators_status_expiry",
        table_name="threat_indicators",
    )
    op.drop_table("threat_indicators")
