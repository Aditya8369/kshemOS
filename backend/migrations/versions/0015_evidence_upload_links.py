"""Add persistent single-use evidence upload link ledger and zero-token audit events."""

from alembic import op
import sqlalchemy as sa

revision = "0015_evidence_upload_links"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_upload_links",
        sa.Column("link_id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(128), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("max_uses", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("uses_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revoked_by", sa.String(128), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ev_upload_links_case", "evidence_upload_links", ["case_id", "revoked"])

    op.create_table(
        "evidence_upload_link_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("link_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("detail", sa.String(256), nullable=False, server_default=""),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ev_upload_events_link", "evidence_upload_link_events", ["link_id", "occurred_at"])


def downgrade():
    op.drop_index("ix_ev_upload_events_link", table_name="evidence_upload_link_events")
    op.drop_table("evidence_upload_link_events")
    op.drop_index("ix_ev_upload_links_case", table_name="evidence_upload_links")
    op.drop_table("evidence_upload_links")
