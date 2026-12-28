"""Durable mule account freeze dispatch ledger, dual-approval unfreeze gate & audit trail."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint, and_, create_engine, select
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session


class SelfApprovalForbiddenError(PermissionError):
    """Raised when the unfreeze requester attempts to self-approve release."""


class FreezeTransitionError(ValueError):
    """Raised on illegal freeze/unfreeze state transitions."""


class MuleFreezeRequestRow(Base):
    __tablename__ = "mule_freeze_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_mule_freeze_tenant_idem"),
        Index("ix_mule_freeze_case_acct", "case_id", "account_id"),
    )

    freeze_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    case_id: Mapped[str] = mapped_column(String(128), nullable=False)
    account_id: Mapped[str] = mapped_column(String(128), nullable=False)
    bank_code: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DISPATCHED")
    unfreeze_requested_by: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MuleFreezeApprovalRow(Base):
    __tablename__ = "mule_freeze_approvals"
    __table_args__ = (UniqueConstraint("freeze_id", "approver_id", name="uq_mule_unfreeze_approver"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    freeze_id: Mapped[str] = mapped_column(String(64), nullable=False)
    approver_id: Mapped[str] = mapped_column(String(128), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MuleFreezeAuditRow(Base):
    __tablename__ = "mule_freeze_audit"
    __table_args__ = (Index("ix_mule_freeze_audit_id", "freeze_id", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    freeze_id: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MuleFreezeLedger:
    """Persistent mule-account freeze workflow with idempotent dispatch & dual-approval unfreeze."""

    REQUIRED_UNFREEZE_APPROVALS = 2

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
        tables = [MuleFreezeRequestRow.__table__, MuleFreezeApprovalRow.__table__, MuleFreezeAuditRow.__table__]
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
    def _audit(session, *, freeze_id: str, from_status: Optional[str], to_status: str, actor_id: str, reason: str = "") -> None:
        session.add(
            MuleFreezeAuditRow(
                freeze_id=freeze_id,
                from_status=from_status,
                to_status=to_status,
                actor_id=actor_id,
                reason=reason[:256],
                created_at=datetime.now(timezone.utc),
            )
        )

    def dispatch_freeze(
        self,
        *,
        tenant_id: str,
        idempotency_key: str,
        case_id: str,
        account_id: str,
        bank_code: str,
        actor_id: str,
    ) -> dict[str, Any]:
        """Idempotently record a bank freeze dispatch."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            existing = session.execute(
                select(MuleFreezeRequestRow).where(
                    and_(
                        MuleFreezeRequestRow.tenant_id == tenant_id,
                        MuleFreezeRequestRow.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return {
                    "freeze_id": existing.freeze_id,
                    "duplicate": True,
                    "status": existing.status,
                    "case_id": existing.case_id,
                    "account_id": existing.account_id,
                    "bank_code": existing.bank_code,
                }
            freeze_id = f"FRZ-{uuid.uuid4().hex[:10].upper()}"
            session.add(
                MuleFreezeRequestRow(
                    freeze_id=freeze_id,
                    tenant_id=tenant_id,
                    idempotency_key=idempotency_key,
                    case_id=case_id,
                    account_id=account_id,
                    bank_code=bank_code.upper(),
                    status="DISPATCHED",
                    created_at=now,
                    updated_at=now,
                )
            )
            self._audit(session, freeze_id=freeze_id, from_status=None, to_status="DISPATCHED", actor_id=actor_id)
            session.commit()
            return {
                "freeze_id": freeze_id,
                "duplicate": False,
                "status": "DISPATCHED",
                "case_id": case_id,
                "account_id": account_id,
                "bank_code": bank_code.upper(),
            }

    def acknowledge_freeze(self, *, freeze_id: str, actor_id: str, bank_ref: str = "") -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = session.get(MuleFreezeRequestRow, freeze_id)
            if row is None:
                raise KeyError(f"Unknown freeze_id: {freeze_id}")
            if row.status != "DISPATCHED":
                raise FreezeTransitionError(f"Cannot acknowledge freeze in status {row.status}")
            prev = row.status
            row.status = "ACKNOWLEDGED"
            row.updated_at = datetime.now(timezone.utc)
            self._audit(session, freeze_id=freeze_id, from_status=prev, to_status="ACKNOWLEDGED", actor_id=actor_id, reason=bank_ref)
            session.commit()
            return {"freeze_id": freeze_id, "status": row.status}

    def request_unfreeze(self, *, freeze_id: str, actor_id: str, reason: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = session.get(MuleFreezeRequestRow, freeze_id)
            if row is None:
                raise KeyError(f"Unknown freeze_id: {freeze_id}")
            if row.status != "ACKNOWLEDGED":
                raise FreezeTransitionError(f"Cannot request unfreeze from status {row.status}")
            prev = row.status
            row.status = "UNFREEZE_REQUESTED"
            row.unfreeze_requested_by = actor_id
            row.updated_at = datetime.now(timezone.utc)
            self._audit(session, freeze_id=freeze_id, from_status=prev, to_status="UNFREEZE_REQUESTED", actor_id=actor_id, reason=reason)
            session.commit()
            return {"freeze_id": freeze_id, "status": row.status, "unfreeze_requested_by": actor_id}

    def approve_unfreeze(self, *, freeze_id: str, approver_id: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = session.get(MuleFreezeRequestRow, freeze_id)
            if row is None:
                raise KeyError(f"Unknown freeze_id: {freeze_id}")
            if row.status != "UNFREEZE_REQUESTED":
                raise FreezeTransitionError(f"No pending unfreeze request (status={row.status})")
            if approver_id == row.unfreeze_requested_by:
                raise SelfApprovalForbiddenError("Unfreeze requester cannot self-approve release")

            existing = session.execute(
                select(MuleFreezeApprovalRow).where(
                    and_(
                        MuleFreezeApprovalRow.freeze_id == freeze_id,
                        MuleFreezeApprovalRow.approver_id == approver_id,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                session.add(
                    MuleFreezeApprovalRow(
                        freeze_id=freeze_id,
                        approver_id=approver_id,
                        approved_at=datetime.now(timezone.utc),
                    )
                )
                session.flush()
                self._audit(session, freeze_id=freeze_id, from_status="UNFREEZE_REQUESTED", to_status="UNFREEZE_APPROVED", actor_id=approver_id)

            approvals = session.execute(
                select(MuleFreezeApprovalRow).where(MuleFreezeApprovalRow.freeze_id == freeze_id)
            ).scalars().all()
            count = len(approvals)
            if count >= self.REQUIRED_UNFREEZE_APPROVALS:
                row.status = "RELEASED"
                row.updated_at = datetime.now(timezone.utc)
                self._audit(session, freeze_id=freeze_id, from_status="UNFREEZE_REQUESTED", to_status="RELEASED", actor_id=approver_id, reason=f"approvals={count}")
            session.commit()
            return {"freeze_id": freeze_id, "status": row.status, "approvals": count}

    def list_audit(self, freeze_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(MuleFreezeAuditRow)
                .where(MuleFreezeAuditRow.freeze_id == freeze_id)
                .order_by(MuleFreezeAuditRow.id.asc())
            ).scalars().all()
            return [
                {
                    "freeze_id": r.freeze_id,
                    "from_status": r.from_status,
                    "to_status": r.to_status,
                    "actor_id": r.actor_id,
                    "reason": r.reason,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]


mule_freeze_ledger = MuleFreezeLedger()
