"""Durable single-use evidence upload link ledger with SHA-256 token hashing & CAS quota."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Index, Integer, String, and_, create_engine, select, update
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session


class UploadLinkError(PermissionError):
    """Base error for upload link validation/consumption failures."""


class EvidenceUploadLinkRow(Base):
    __tablename__ = "evidence_upload_links"
    __table_args__ = (Index("ix_ev_upload_links_case", "case_id", "revoked"),)

    link_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(128), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    uses_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revoked_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EvidenceUploadLinkEventRow(Base):
    __tablename__ = "evidence_upload_link_events"
    __table_args__ = (Index("ix_ev_upload_events_link", "link_id", "occurred_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    link_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    detail: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class EvidenceUploadLinkLedger:
    """Persistent, digest-only upload-link registry enforcing atomic CAS single/multi-use quotas."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [EvidenceUploadLinkRow.__table__, EvidenceUploadLinkEventRow.__table__]
        if self._engine is not None and self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            if self._engine is not None:
                Base.metadata.create_all(bind=self._engine, tables=tables)
            else:
                try:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                except RuntimeError:
                    self._engine = create_engine(
                        "sqlite:///:memory:",
                        connect_args={"check_same_thread": False},
                        poolclass=StaticPool,
                        future=True,
                    )
                    self._session_factory = sessionmaker(
                        bind=self._engine,
                        autoflush=False,
                        autocommit=False,
                        expire_on_commit=False,
                    )
                    Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    @staticmethod
    def _record_event(session, *, link_id: str, event_type: str, actor_id: str = "system", detail: str = "", when: datetime | None = None) -> None:
        session.add(
            EvidenceUploadLinkEventRow(
                link_id=link_id,
                event_type=event_type,
                actor_id=actor_id,
                detail=detail[:256],
                occurred_at=_ensure_utc(when or datetime.now(timezone.utc)),
            )
        )

    def create_link(
        self,
        *,
        case_id: str,
        max_uses: int = 1,
        ttl_minutes: int = 60,
        actor_id: str = "system",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if max_uses < 1:
            raise ValueError("max_uses must be >= 1")
        created = _ensure_utc(now or datetime.now(timezone.utc))
        expires = created + timedelta(minutes=max(1, ttl_minutes))
        raw_token = f"upl_{secrets.token_urlsafe(24)}"
        link_id = f"UPL-{uuid.uuid4().hex[:10].upper()}"
        with self._lock, self._open_session() as session:
            session.add(
                EvidenceUploadLinkRow(
                    link_id=link_id,
                    case_id=case_id,
                    token_hash=_hash_token(raw_token),
                    max_uses=max_uses,
                    uses_count=0,
                    revoked=False,
                    expires_at=expires,
                    created_at=created,
                )
            )
            self._record_event(session, link_id=link_id, event_type="CREATED", actor_id=actor_id, detail=f"max_uses={max_uses}", when=created)
            session.commit()
        return {
            "link_id": link_id,
            "case_id": case_id,
            "max_uses": max_uses,
            "expires_at": expires.isoformat(),
            "token_once": raw_token,
        }

    def consume_link(self, *, raw_token: str, actor_id: str = "citizen", now: datetime | None = None) -> dict[str, Any]:
        """Atomically consume one quota slot if active, unexpired, and unrevoked."""
        current = _ensure_utc(now or datetime.now(timezone.utc))
        th = _hash_token(raw_token)
        with self._lock, self._open_session() as session:
            row = session.execute(select(EvidenceUploadLinkRow).where(EvidenceUploadLinkRow.token_hash == th)).scalar_one_or_none()
            if row is None or not hmac.compare_digest(row.token_hash, th):
                raise UploadLinkError("Invalid upload link token")
            if row.revoked:
                self._record_event(session, link_id=row.link_id, event_type="REVOKED", actor_id=actor_id, when=current)
                session.commit()
                raise UploadLinkError("Upload link has been revoked")
            if current >= _ensure_utc(row.expires_at):
                self._record_event(session, link_id=row.link_id, event_type="EXPIRED", actor_id=actor_id, when=current)
                session.commit()
                raise UploadLinkError("Upload link has expired")

            res = session.execute(
                update(EvidenceUploadLinkRow)
                .where(
                    and_(
                        EvidenceUploadLinkRow.link_id == row.link_id,
                        EvidenceUploadLinkRow.revoked.is_(False),
                        EvidenceUploadLinkRow.uses_count < EvidenceUploadLinkRow.max_uses,
                    )
                )
                .values(uses_count=EvidenceUploadLinkRow.uses_count + 1)
            )
            if (res.rowcount or 0) != 1:
                self._record_event(session, link_id=row.link_id, event_type="QUOTA_EXCEEDED", actor_id=actor_id, when=current)
                session.commit()
                raise UploadLinkError("Upload link quota exceeded")

            self._record_event(session, link_id=row.link_id, event_type="USED", actor_id=actor_id, when=current)
            session.commit()
            return {"link_id": row.link_id, "case_id": row.case_id, "remaining_uses": max(0, row.max_uses - (row.uses_count + 1 if res.rowcount else row.uses_count))}

    def revoke_link(self, *, link_id: str, actor_id: str, reason: str = "") -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(EvidenceUploadLinkRow, link_id)
            if row is None:
                raise KeyError(f"Unknown link_id: {link_id}")
            row.revoked = True
            row.revoked_by = actor_id
            self._record_event(session, link_id=link_id, event_type="REVOKED", actor_id=actor_id, detail=reason, when=now)
            session.commit()
            return {"link_id": link_id, "revoked": True, "revoked_by": actor_id}

    def list_events(self, link_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(EvidenceUploadLinkEventRow)
                .where(EvidenceUploadLinkEventRow.link_id == link_id)
                .order_by(EvidenceUploadLinkEventRow.occurred_at.asc())
            ).scalars().all()
            return [
                {
                    "link_id": r.link_id,
                    "event_type": r.event_type,
                    "actor_id": r.actor_id,
                    "detail": r.detail,
                    "occurred_at": _ensure_utc(r.occurred_at).isoformat(),
                }
                for r in rows
            ]


evidence_upload_link_ledger = EvidenceUploadLinkLedger()
