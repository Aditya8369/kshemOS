"""Add persistent regional threat mesh advisory lifecycle and privacy budget tables."""

from alembic import op
import sqlalchemy as sa

revision = "0011_regional_threat_mesh"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mesh_advisory_ledger",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("advisory_id", sa.String(128), nullable=False),
        sa.Column("from_status", sa.String(40), nullable=True),
        sa.Column("to_status", sa.String(40), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("transitioned_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mesh_advisory_ledger_adv", "mesh_advisory_ledger", ["advisory_id", "version"])

    op.create_table(
        "mesh_privacy_budget_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("client_id", sa.String(128), nullable=False),
        sa.Column("cell_key", sa.String(64), nullable=False),
        sa.Column("queried_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mesh_privacy_budget_lookup", "mesh_privacy_budget_events", ["client_id", "queried_at"])


def downgrade():
    op.drop_index("ix_mesh_privacy_budget_lookup", table_name="mesh_privacy_budget_events")
    op.drop_table("mesh_privacy_budget_events")
    op.drop_index("ix_mesh_advisory_ledger_adv", table_name="mesh_advisory_ledger")
    op.drop_table("mesh_advisory_ledger")
