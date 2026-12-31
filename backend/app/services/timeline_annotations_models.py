"""SQLAlchemy models for persistent timeline annotations, immutable edit revisions & tombstones."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class TimelineAnnotationRow(Base):
    __tablename__ = "timeline_annotations"
    __table_args__ = (
        Index("ix_timeline_ann_tenant_inc", "tenant_id", "incident_id", "deleted"),
    )

    annotation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    incident_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    timestamp_iso: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    bookmarked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    creator: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TimelineAnnotationRevisionRow(Base):
    __tablename__ = "timeline_annotation_revisions"
    __table_args__ = (Index("ix_timeline_ann_rev", "annotation_id", "revision_num"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    annotation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    revision_num: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_note: Mapped[str] = mapped_column(Text, nullable=False)
    edited_by: Mapped[str] = mapped_column(String(128), nullable=False)
    edited_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
