"""Add persistent timeline annotations, immutable edit revisions, and soft-delete tombstones."""

from alembic import op
import sqlalchemy as sa

revision = "0015_timeline_annotations"
down_revision = "0014_merge_0013_heads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "timeline_annotations",
        sa.Column("annotation_id", sa.String(64), primary_key=True),
        sa.Column("tenant_id", sa.String(128), nullable=False),
        sa.Column("incident_id", sa.String(128), nullable=False),
        sa.Column("event_ref", sa.String(128), nullable=True),
        sa.Column("timestamp_iso", sa.String(64), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("bookmarked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("creator", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("deleted_by", sa.String(128), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_timeline_ann_tenant_inc", "timeline_annotations", ["tenant_id", "incident_id", "deleted"])

    op.create_table(
        "timeline_annotation_revisions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("annotation_id", sa.String(64), nullable=False),
        sa.Column("revision_num", sa.Integer(), nullable=False),
        sa.Column("previous_note", sa.Text(), nullable=False),
        sa.Column("edited_by", sa.String(128), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_timeline_ann_rev", "timeline_annotation_revisions", ["annotation_id", "revision_num"])


def downgrade():
    op.drop_index("ix_timeline_ann_rev", table_name="timeline_annotation_revisions")
    op.drop_table("timeline_annotation_revisions")
    op.drop_index("ix_timeline_ann_tenant_inc", table_name="timeline_annotations")
    op.drop_table("timeline_annotations")
