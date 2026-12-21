"""SQLAlchemy models for durable DPDP Act 2023 retention, legal holds, and erasure tombstones."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class DPDPRetentionRow(Base):
    """Durable DPDP retention record with per-record DEK envelope and lease metadata."""

    __tablename__ = "dpdp_retention_records"
    __table_args__ = (
        Index("ix_dpdp_retention_status_expires", "status", "expires_at"),
        Index("ix_dpdp_retention_lease", "status", "lease_expires_at"),
    )

    record_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    legal_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ciphertext_pii: Mapped[str] = mapped_column(Text, nullable=False)
    dek_b64: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    erased: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    erasure_receipt_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    lease_owner: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class DPDPLegalHoldRow(Base):
    """Named evidentiary or statutory legal hold blocking cryptographic erasure."""

    __tablename__ = "dpdp_legal_holds"
    __table_args__ = (
        UniqueConstraint("record_id", "hold_id", name="uq_dpdp_record_hold"),
        Index("ix_dpdp_legal_holds_active", "record_id", "active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("dpdp_retention_records.record_id", ondelete="CASCADE"),
        nullable=False,
    )
    hold_id: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class DPDPErasureTombstoneRow(Base):
    """Immutable zero-PII proof emitted when a record's DEK is cryptographically shredded."""

    __tablename__ = "dpdp_erasure_tombstones"

    record_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="dpdp-2023-v1")
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    target_digest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    erasure_receipt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    erased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
