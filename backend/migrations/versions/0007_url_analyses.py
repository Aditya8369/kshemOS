"""Persist URL phishing and reputation analysis history."""

from alembic import op
import sqlalchemy as sa

revision = "0007_url_analyses"
down_revision = "0006_merge_0005_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "url_analyses",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_subject", sa.String(128), nullable=False),
        sa.Column("normalized_url", sa.Text(), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.Column("risk_score", sa.Integer(), nullable=False),
        sa.Column("risk_level", sa.String(32), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("reputation_summary", sa.JSON(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_url_analyses_user_created", "url_analyses", ["user_subject", "created_at"])
    op.create_index("ix_url_analyses_domain", "url_analyses", ["domain"])


def downgrade():
    op.drop_index("ix_url_analyses_domain", table_name="url_analyses")
    op.drop_index("ix_url_analyses_user_created", table_name="url_analyses")
    op.drop_table("url_analyses")
