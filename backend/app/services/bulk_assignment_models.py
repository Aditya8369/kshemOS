"""SQLAlchemy models for persistent bulk incident assignment batches and per-item audit logs."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class BulkAssignmentBatchRow(Base):
    __tablename__ = "bulk_assignment_batches"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_bulk_assign_tenant_idem"),
        Index("ix_bulk_assign_batches_tenant_ts", "tenant_id", "created_at"),
    )

    bulk_operation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    target_responder: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default="BEST_EFFORT")
    preview_token: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    succeeded: Mapped[list] = mapped_column(JSON, nullable=False)
    failed: Mapped[list] = mapped_column(JSON, nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class BulkAssignmentItemRow(Base):
    __tablename__ = "bulk_assignment_items"
    __table_args__ = (Index("ix_bulk_assign_items_batch", "bulk_operation_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bulk_operation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[str] = mapped_column(String(128), nullable=False)
    previous_assignee: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    new_assignee: Mapped[str] = mapped_column(String(128), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
