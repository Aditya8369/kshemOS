"""Thread-safe persistent emergency killswitch guard with dual-control quorum & hash-chained audit."""

from __future__ import annotations

import hashlib
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint, and_, create_engine, select
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session


class KillswitchConflictError(ValueError):
    """Raised on stale CAS version or invalid killswitch transition."""


class SelfApprovalForbiddenError(PermissionError):
    """Raised when the requester attempts to self-approve a dual-control release."""


class KillswitchStateRow(Base):
    __tablename__ = "killswitch_states"

    switch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="INACTIVE")
    quorum_required: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    requested_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    reason: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class KillswitchApprovalRow(Base):
    __tablename__ = "killswitch_approvals"
    __table_args__ = (
        UniqueConstraint("switch_id", "action", "request_version", "approver_id", name="uq_ks_approval"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    switch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    approver_id: Mapped[str] = mapped_column(String(128), nullable=False)
    request_version: Mapped[int] = mapped_column(Integer, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class KillswitchAuditRow(Base):
    __tablename__ = "killswitch_audit_chain"
    __table_args__ = (Index("ix_ks_audit_switch_seq", "switch_id", "seq"),)

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    switch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    detail: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    prev_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _compute_entry_hash(prev_hash: str, switch_id: str, event_type: str, actor_id: str, detail: str) -> str:
    payload = f"{prev_hash}|{switch_id}|{event_type}|{actor_id}|{detail}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class EmergencyKillswitchGuard:
    """Thread-safe, durable dual-control killswitch state machine with tamper-evident audit chain."""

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
        tables = [KillswitchStateRow.__table__, KillswitchApprovalRow.__table__, KillswitchAuditRow.__table__]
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

    def _get_or_create(self, session, switch_id: str, quorum_required: int = 2) -> KillswitchStateRow:
        row = session.get(KillswitchStateRow, switch_id)
        if row is None:
            row = KillswitchStateRow(
                switch_id=switch_id,
                status="INACTIVE",
                quorum_required=max(2, quorum_required),
                version=1,
                updated_at=datetime.now(timezone.utc),
            )
            session.add(row)
            session.flush()
        return row

    def _append_audit(self, session, *, switch_id: str, event_type: str, actor_id: str, detail: str = "") -> None:
        last = session.execute(
            select(KillswitchAuditRow)
            .where(KillswitchAuditRow.switch_id == switch_id)
            .order_by(KillswitchAuditRow.seq.desc())
            .limit(1)
        ).scalar_one_or_none()
        prev_hash = last.entry_hash if last is not None else "0" * 64
        entry_hash = _compute_entry_hash(prev_hash, switch_id, event_type, actor_id, detail)
        session.add(
            KillswitchAuditRow(
                switch_id=switch_id,
                event_type=event_type,
                actor_id=actor_id,
                detail=detail[:256],
                prev_hash=prev_hash,
                entry_hash=entry_hash,
                created_at=datetime.now(timezone.utc),
            )
        )
        session.flush()

    def get_state(self, switch_id: str = "global") -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = self._get_or_create(session, switch_id)
            session.commit()
            return {
                "switch_id": row.switch_id,
                "status": row.status,
                "quorum_required": row.quorum_required,
                "requested_by": row.requested_by,
                "reason": row.reason,
                "version": row.version,
            }

    def activate(self, *, switch_id: str = "global", actor_id: str, reason: str, expected_version: int | None = None) -> dict[str, Any]:
        """Immediate emergency lockout activation persisted durably with hash-chained audit."""
        with self._lock, self._open_session() as session:
            row = self._get_or_create(session, switch_id)
            if expected_version is not None and row.version != expected_version:
                raise KillswitchConflictError(f"Expected version {expected_version}, actual {row.version}")
            row.status = "ACTIVE"
            row.requested_by = actor_id
            row.reason = reason[:256]
            row.version += 1
            row.updated_at = datetime.now(timezone.utc)
            self._append_audit(session, switch_id=switch_id, event_type="ACTIVATE", actor_id=actor_id, detail=reason)
            session.commit()
            return {"switch_id": row.switch_id, "status": row.status, "version": row.version}

    def request_release(self, *, switch_id: str = "global", actor_id: str, reason: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = self._get_or_create(session, switch_id)
            if row.status != "ACTIVE":
                raise KillswitchConflictError(f"Cannot request release when status is {row.status}")
            row.status = "RELEASE_REQUESTED"
            row.requested_by = actor_id
            row.reason = reason[:256]
            row.version += 1
            row.updated_at = datetime.now(timezone.utc)
            self._append_audit(session, switch_id=switch_id, event_type="REQUEST_RELEASE", actor_id=actor_id, detail=reason)
            session.commit()
            return {"switch_id": row.switch_id, "status": row.status, "version": row.version, "requested_by": actor_id}

    def approve_release(self, *, switch_id: str = "global", approver_id: str) -> dict[str, Any]:
        """Record distinct non-requester approval; transitions to INACTIVE once quorum is met."""
        with self._lock, self._open_session() as session:
            row = self._get_or_create(session, switch_id)
            if row.status != "RELEASE_REQUESTED":
                raise KillswitchConflictError(f"No pending release request (status={row.status})")
            if approver_id == row.requested_by:
                raise SelfApprovalForbiddenError("Requester cannot self-approve killswitch release")

            req_ver = row.version
            existing = session.execute(
                select(KillswitchApprovalRow).where(
                    and_(
                        KillswitchApprovalRow.switch_id == switch_id,
                        KillswitchApprovalRow.action == "RELEASE",
                        KillswitchApprovalRow.request_version == req_ver,
                        KillswitchApprovalRow.approver_id == approver_id,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    KillswitchApprovalRow(
                        switch_id=switch_id,
                        action="RELEASE",
                        approver_id=approver_id,
                        request_version=req_ver,
                        approved_at=datetime.now(timezone.utc),
                    )
                )
                session.flush()
                self._append_audit(session, switch_id=switch_id, event_type="APPROVE_RELEASE", actor_id=approver_id)

            approvals = session.execute(
                select(KillswitchApprovalRow).where(
                    and_(
                        KillswitchApprovalRow.switch_id == switch_id,
                        KillswitchApprovalRow.action == "RELEASE",
                        KillswitchApprovalRow.request_version == req_ver,
                    )
                )
            ).scalars().all()
            count = len(approvals)
            if count >= row.quorum_required:
                row.status = "INACTIVE"
                row.requested_by = None
                row.version += 1
                row.updated_at = datetime.now(timezone.utc)
                self._append_audit(session, switch_id=switch_id, event_type="RELEASED", actor_id=approver_id, detail=f"quorum={count}")
            session.commit()
            return {"switch_id": row.switch_id, "status": row.status, "approvals": count, "quorum_required": row.quorum_required, "version": row.version}

    def verify_audit_chain(self, switch_id: str = "global") -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(KillswitchAuditRow)
                .where(KillswitchAuditRow.switch_id == switch_id)
                .order_by(KillswitchAuditRow.seq.asc())
            ).scalars().all()
            expected_prev = "0" * 64
            for r in rows:
                if r.prev_hash != expected_prev:
                    return {"valid": False, "broken_seq": r.seq, "entries": len(rows)}
                recomputed = _compute_entry_hash(r.prev_hash, r.switch_id, r.event_type, r.actor_id, r.detail)
                if recomputed != r.entry_hash:
                    return {"valid": False, "broken_seq": r.seq, "entries": len(rows)}
                expected_prev = r.entry_hash
            return {"valid": True, "entries": len(rows), "head_hash": expected_prev}


emergency_killswitch_guard = EmergencyKillswitchGuard()
