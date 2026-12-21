"""Persist one ordered transaction snapshot per Money Trail investigation."""

import sqlalchemy as sa
from alembic import op

revision = "0011_money_trail_cases"
down_revision = "0010_impersonation_cases"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "money_trail_cases",
        sa.Column("case_id", sa.String(128), primary_key=True),
        sa.Column("transactions", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("money_trail_cases")
