"""Add persistent command drill sessions, idempotent actions, and after-action receipts."""

from alembic import op
import sqlalchemy as sa

revision = "0015_drills"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "drill_sessions",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("scenario_id", sa.String(64), nullable=False),
        sa.Column("participant_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "drill_actions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("action_code", sa.String(64), nullable=False),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("session_id", "idempotency_key", name="uq_drill_session_idem"),
    )
    op.create_index("ix_drill_actions_session", "drill_actions", ["session_id", "id"])

    op.create_table(
        "drill_receipts",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("scenario_id", sa.String(64), nullable=False),
        sa.Column("participant_id", sa.String(128), nullable=False),
        sa.Column("total_score", sa.Integer(), nullable=False),
        sa.Column("action_count", sa.Integer(), nullable=False),
        sa.Column("receipt_sha256", sa.String(64), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("drill_receipts")
    op.drop_index("ix_drill_actions_session", table_name="drill_actions")
    op.drop_table("drill_actions")
    op.drop_table("drill_sessions")
