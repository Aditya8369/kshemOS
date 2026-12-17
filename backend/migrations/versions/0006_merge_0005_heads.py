"""Merge parallel 0005 Alembic heads into a single linear head."""

revision = "0006_merge_0005_heads"
down_revision = (
    "0005_integration_credentials",
    "0005_security_event_correlation",
    "0005_threat_intelligence",
)
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
