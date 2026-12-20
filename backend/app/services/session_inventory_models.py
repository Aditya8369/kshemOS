"""SQLAlchemy models for durable session inventory, refresh token families, and revocation epochs."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class AuthSessionRow(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_principal_active", "principal_id", "revoked"),
        Index("ix_auth_sessions_family", "token_family_id"),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    principal_id: Mapped[str] = mapped_column(String(128), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    token_family_id: Mapped[str] = mapped_column(String(64), nullable=False)
    revocation_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    device_label: Mapped[str] = mapped_column(String(80), nullable=False, default="Web Browser")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)


class RefreshTokenRow(Base):
    __tablename__ = "refresh_token_families"
    __table_args__ = (Index("ix_refresh_tokens_family", "token_family_id", "status"),)

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    token_family_id: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    principal_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class PrincipalEpochRow(Base):
    __tablename__ = "principal_revocation_epochs"

    principal_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    revocation_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SessionAuditRow(Base):
    __tablename__ = "session_audit_events"
    __table_args__ = (Index("ix_session_audit_principal_ts", "principal_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    principal_id: Mapped[str] = mapped_column(String(128), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    detail: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
