"""SQLAlchemy models for durable threat intelligence feed health, probes, and outage episodes."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class TIFeedSourceRow(Base):
    __tablename__ = "ti_feed_sources"

    source_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    provider: Mapped[str] = mapped_column(String(128), nullable=False)
    feed_type: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    polling_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    breaker_state: Mapped[str] = mapped_column(String(24), nullable=False, default="CLOSED")
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_successes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_summary: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    counts: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class TIFeedProbeRow(Base):
    __tablename__ = "ti_feed_probes"
    __table_args__ = (Index("ix_ti_feed_probes_src_ts", "source_id", "probed_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_summary: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    probed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TIFeedOutageEpisodeRow(Base):
    __tablename__ = "ti_feed_health_events"
    __table_args__ = (Index("ix_ti_feed_outages_src", "source_id", "opened_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(128), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    mttr_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
