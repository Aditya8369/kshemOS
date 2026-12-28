"""Add persistent threat intelligence feed health, probes, and outage episode tables."""

from alembic import op
import sqlalchemy as sa

revision = "0015_feed_health"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ti_feed_sources",
        sa.Column("source_id", sa.String(128), primary_key=True),
        sa.Column("provider", sa.String(128), nullable=False),
        sa.Column("feed_type", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("polling_interval_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("breaker_state", sa.String(24), nullable=False, server_default="CLOSED"),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("consecutive_successes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_summary", sa.String(256), nullable=True),
        sa.Column("counts", sa.JSON(), nullable=False),
    )

    op.create_table(
        "ti_feed_probes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_id", sa.String(128), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_summary", sa.String(256), nullable=True),
        sa.Column("probed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ti_feed_probes_src_ts", "ti_feed_probes", ["source_id", "probed_at"])

    op.create_table(
        "ti_feed_health_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_id", sa.String(128), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mttr_seconds", sa.Float(), nullable=True),
    )
    op.create_index("ix_ti_feed_outages_src", "ti_feed_health_events", ["source_id", "opened_at"])


def downgrade():
    op.drop_index("ix_ti_feed_outages_src", table_name="ti_feed_health_events")
    op.drop_table("ti_feed_health_events")
    op.drop_index("ix_ti_feed_probes_src_ts", table_name="ti_feed_probes")
    op.drop_table("ti_feed_probes")
    op.drop_table("ti_feed_sources")
