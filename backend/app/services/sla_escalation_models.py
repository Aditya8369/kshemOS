"""SQLAlchemy models for persistent adaptive SLA trackers, breach events, and shift handoffs."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class SLATrackerRow(Base):
    __tablename__ = "sla_trackers"
    __table_args__ = (
        Index("ix_sla_trackers_officer", "assigned_officer", "acknowledged", "paused"),
        Index("ix_sla_trackers_due", "due_at", "acknowledged", "paused"),
    )

    incident_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    assigned_officer: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    escalation_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lease_owner: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class SLAEscalationEventRow(Base):
    __tablename__ = "sla_escalation_events"
    __table_args__ = (
        UniqueConstraint("incident_id", "escalation_level", name="uq_sla_incident_level"),
        Index("ix_sla_events_incident", "incident_id", "escalated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(String(128), nullable=False)
    escalation_level: Mapped[int] = mapped_column(Integer, nullable=False)
    target_role: Mapped[str] = mapped_column(String(32), nullable=False)
    assigned_officer: Mapped[str] = mapped_column(String(128), nullable=False)
    escalated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SLAShiftHandoffRow(Base):
    __tablename__ = "sla_shift_handoffs"

    handoff_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    outgoing_officer: Mapped[str] = mapped_column(String(128), nullable=False)
    incoming_officer: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    open_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    breached_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
