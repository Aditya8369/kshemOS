"""SQLAlchemy models for persistent evidence export redaction profiles and export receipt ledger."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class RedactionProfileRow(Base):
    __tablename__ = "redaction_profiles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "profile_id", "version_num", name="uq_redaction_profile_ver"),
        Index("ix_redaction_profiles_lookup", "tenant_id", "profile_id", "version_num"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, default="global")
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    version_num: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    purpose: Mapped[str] = mapped_column(String(256), nullable=False)
    remove_fields: Mapped[list] = mapped_column(JSON, nullable=False)
    mask_fields: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RedactionExportReceiptRow(Base):
    __tablename__ = "redaction_export_receipts"
    __table_args__ = (Index("ix_redaction_receipts_tenant_ts", "tenant_id", "generated_at"),)

    export_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False, default="global")
    profile_id: Mapped[str] = mapped_column(String(64), nullable=False)
    profile_version: Mapped[str] = mapped_column(String(32), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    removed_fields: Mapped[list] = mapped_column(JSON, nullable=False)
    masked_fields: Mapped[list] = mapped_column(JSON, nullable=False)
    output_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    generated_by: Mapped[str] = mapped_column(String(128), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
