"""Add persistent chain-of-custody artifacts, entries, and Merkle checkpoints."""

from alembic import op
import sqlalchemy as sa

revision = "0015_custody_ledger"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "custody_artifacts",
        sa.Column("artifact_id", sa.String(64), primary_key=True),
        sa.Column("filename", sa.String(256), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "custody_entries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("artifact_id", sa.String(64), nullable=False),
        sa.Column("event_index", sa.Integer(), nullable=False),
        sa.Column("timestamp", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("actor", sa.String(128), nullable=False),
        sa.Column("recipient", sa.String(128), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("event_hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("artifact_id", "event_index", name="uq_custody_art_idx"),
    )
    op.create_index("ix_custody_entries_art_idx", "custody_entries", ["artifact_id", "event_index"])

    op.create_table(
        "custody_checkpoints",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("artifact_id", sa.String(64), nullable=False),
        sa.Column("from_index", sa.Integer(), nullable=False),
        sa.Column("to_index", sa.Integer(), nullable=False),
        sa.Column("merkle_root", sa.String(64), nullable=False),
        sa.Column("anchored_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_custody_ckpt_art", "custody_checkpoints", ["artifact_id", "to_index"])


def downgrade():
    op.drop_index("ix_custody_ckpt_art", table_name="custody_checkpoints")
    op.drop_table("custody_checkpoints")
    op.drop_index("ix_custody_entries_art_idx", table_name="custody_entries")
    op.drop_table("custody_entries")
    op.drop_table("custody_artifacts")
