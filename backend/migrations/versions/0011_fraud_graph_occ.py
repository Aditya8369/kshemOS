"""Add persistent versioned fraud graph OCC tables and append-only delta log."""

from alembic import op
import sqlalchemy as sa

revision = "0011_fraud_graph_occ"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fraud_graph_meta",
        sa.Column("graph_id", sa.String(64), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "fraud_graph_nodes",
        sa.Column("node_id", sa.String(256), primary_key=True),
        sa.Column("jurisdictions", sa.JSON(), nullable=False),
        sa.Column("case_ids", sa.JSON(), nullable=False),
    )

    op.create_table(
        "fraud_graph_edges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(256), nullable=False),
        sa.Column("target", sa.String(256), nullable=False),
        sa.Column("relationship_type", sa.String(64), nullable=False),
        sa.Column("jurisdiction", sa.String(64), nullable=False),
        sa.Column("case_id", sa.String(128), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("source_engine", sa.String(64), nullable=False, server_default="manual"),
        sa.Column("observed_at", sa.String(64), nullable=True),
        sa.Column("created_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_index("ix_fraud_graph_edges_jurisdiction", "fraud_graph_edges", ["jurisdiction"])
    op.create_index("ix_fraud_graph_edges_case", "fraud_graph_edges", ["case_id"])

    op.create_table(
        "fraud_graph_deltas",
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("op_type", sa.String(32), nullable=False, server_default="ADD_EDGE"),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_fraud_graph_deltas_version", "fraud_graph_deltas", ["version"])


def downgrade():
    op.drop_index("ix_fraud_graph_deltas_version", table_name="fraud_graph_deltas")
    op.drop_table("fraud_graph_deltas")
    op.drop_index("ix_fraud_graph_edges_case", table_name="fraud_graph_edges")
    op.drop_index("ix_fraud_graph_edges_jurisdiction", table_name="fraud_graph_edges")
    op.drop_table("fraud_graph_edges")
    op.drop_table("fraud_graph_nodes")
    op.drop_table("fraud_graph_meta")
