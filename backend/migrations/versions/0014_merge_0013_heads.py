"""Merge the parallel 0013 schema branches into a single Alembic head."""

revision = "0014_merge_0013_heads"
down_revision = (
    "0013_emergency_killswitch",
    "0013_export_redaction",
    "0013_rule_versioning",
    "0013_sla_escalation",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
