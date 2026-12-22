"""Add durable immutable scam rule-bundle versioning, promotions, and shadow diff tables."""

from alembic import op
import sqlalchemy as sa

revision = "0013_rule_versioning"
down_revision = "0012_merge_0011_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rule_bundles",
        sa.Column("version", sa.String(64), primary_key=True),
        sa.Column("weights", sa.JSON(), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("digest_sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "rule_registry_meta",
        sa.Column("registry_id", sa.String(64), primary_key=True),
        sa.Column("active_version", sa.String(64), nullable=True),
        sa.Column("pointer_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "rule_bundle_promotions",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("f1", sa.Float(), nullable=True),
        sa.Column("fpr", sa.Float(), nullable=True),
        sa.Column("promoted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rule_promotions_seq", "rule_bundle_promotions", ["seq"])

    op.create_table(
        "rule_shadow_diffs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("baseline_version", sa.String(64), nullable=False),
        sa.Column("candidate_version", sa.String(64), nullable=False),
        sa.Column("input_digest_sha256", sa.String(64), nullable=False),
        sa.Column("baseline_predicted", sa.Boolean(), nullable=False),
        sa.Column("candidate_predicted", sa.Boolean(), nullable=False),
        sa.Column("score_delta", sa.Integer(), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rule_shadow_diffs_candidate", "rule_shadow_diffs", ["candidate_version", "evaluated_at"])


def downgrade():
    op.drop_index("ix_rule_shadow_diffs_candidate", table_name="rule_shadow_diffs")
    op.drop_table("rule_shadow_diffs")
    op.drop_index("ix_rule_promotions_seq", table_name="rule_bundle_promotions")
    op.drop_table("rule_bundle_promotions")
    op.drop_table("rule_registry_meta")
    op.drop_table("rule_bundles")
