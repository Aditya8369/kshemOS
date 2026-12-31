"""Add persistent bulk incident assignment batches and per-item audit events."""

from alembic import op
import sqlalchemy as sa

revision = "0015_bulk_assignment"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "bulk_assignment_batches",
        sa.Column("bulk_operation_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("target_responder", sa.String(128), nullable=False),
        sa.Column("mode", sa.String(24), nullable=False, server_default="BEST_EFFORT"),
        sa.Column("preview_token", sa.String(64), nullable=True),
        sa.Column("succeeded", sa.JSON(), nullable=False),
        sa.Column("failed", sa.JSON(), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_bulk_assign_tenant_idem"),
    )
    op.create_index("ix_bulk_assign_batches_tenant_ts", "bulk_assignment_batches", ["tenant_id", "created_at"])

    op.create_table(
        "bulk_assignment_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("bulk_operation_id", sa.String(64), nullable=False),
        sa.Column("incident_id", sa.String(128), nullable=False),
        sa.Column("previous_assignee", sa.String(128), nullable=True),
        sa.Column("new_assignee", sa.String(128), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bulk_assign_items_batch", "bulk_assignment_items", ["bulk_operation_id"])


def downgrade():
    op.drop_index("ix_bulk_assign_items_batch", table_name="bulk_assignment_items")
    op.drop_table("bulk_assignment_items")
    op.drop_index("ix_bulk_assign_batches_tenant_ts", table_name="bulk_assignment_batches")
    op.drop_table("bulk_assignment_batches")
