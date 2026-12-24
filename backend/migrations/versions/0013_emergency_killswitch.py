"""Add durable dual-control emergency killswitch guard and hash-chained audit ledger."""

from alembic import op
import sqlalchemy as sa

revision = "0013_emergency_killswitch"
down_revision = "0012_merge_0011_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "killswitch_states",
        sa.Column("switch_id", sa.String(64), primary_key=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="INACTIVE"),
        sa.Column("quorum_required", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("requested_by", sa.String(128), nullable=True),
        sa.Column("reason", sa.String(256), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "killswitch_approvals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("switch_id", sa.String(64), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("approver_id", sa.String(128), nullable=False),
        sa.Column("request_version", sa.Integer(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("switch_id", "action", "request_version", "approver_id", name="uq_ks_approval"),
    )

    op.create_table(
        "killswitch_audit_chain",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("switch_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("detail", sa.String(256), nullable=False, server_default=""),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ks_audit_switch_seq", "killswitch_audit_chain", ["switch_id", "seq"])


def downgrade():
    op.drop_index("ix_ks_audit_switch_seq", table_name="killswitch_audit_chain")
    op.drop_table("killswitch_audit_chain")
    op.drop_table("killswitch_approvals")
    op.drop_table("killswitch_states")
