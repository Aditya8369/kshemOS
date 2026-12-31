"""Add durable mule account freeze dispatch ledger, dual-approval gates, and audit trail."""

from alembic import op
import sqlalchemy as sa

revision = "0015_mule_freeze"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mule_freeze_requests",
        sa.Column("freeze_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("case_id", sa.String(128), nullable=False),
        sa.Column("account_id", sa.String(128), nullable=False),
        sa.Column("bank_code", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="DISPATCHED"),
        sa.Column("unfreeze_requested_by", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_mule_freeze_tenant_idem"),
    )
    op.create_index("ix_mule_freeze_case_acct", "mule_freeze_requests", ["case_id", "account_id"])

    op.create_table(
        "mule_freeze_approvals",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("freeze_id", sa.String(64), nullable=False),
        sa.Column("approver_id", sa.String(128), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("freeze_id", "approver_id", name="uq_mule_unfreeze_approver"),
    )

    op.create_table(
        "mule_freeze_audit",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("freeze_id", sa.String(64), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("reason", sa.String(256), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mule_freeze_audit_id", "mule_freeze_audit", ["freeze_id", "id"])


def downgrade():
    op.drop_index("ix_mule_freeze_audit_id", table_name="mule_freeze_audit")
    op.drop_table("mule_freeze_audit")
    op.drop_table("mule_freeze_approvals")
    op.drop_index("ix_mule_freeze_case_acct", table_name="mule_freeze_requests")
    op.drop_table("mule_freeze_requests")
