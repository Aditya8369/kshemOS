"""Merge parallel 0011 migration heads into one Alembic head."""

revision = "0012_merge_0011_heads"
down_revision = (
    "0011_api_key_inventory",
    "0011_dpdp_retention_ledger",
    "0011_fraud_graph_occ",
    "0011_money_trail_cases",
    "0011_regional_threat_mesh",
    "0011_session_inventory",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
