"""Persistent command drill execution ledger, idempotent scoring replay & after-action receipts."""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint, and_, create_engine, select
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session


class DrillSessionRow(Base):
    __tablename__ = "drill_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    participant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class DrillActionRow(Base):
    __tablename__ = "drill_actions"
    __table_args__ = (
        UniqueConstraint("session_id", "idempotency_key", name="uq_drill_session_idem"),
        Index("ix_drill_actions_session", "session_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    action_code: Mapped[str] = mapped_column(String(64), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DrillReceiptRow(Base):
    __tablename__ = "drill_receipts"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False)
    participant_id: Mapped[str] = mapped_column(String(128), nullable=False)
    total_score: Mapped[int] = mapped_column(Integer, nullable=False)
    action_count: Mapped[int] = mapped_column(Integer, nullable=False)
    receipt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _compute_receipt_sha256(
    *, session_id: str, scenario_id: str, participant_id: str, actions: list[dict[str, Any]], total_score: int
) -> str:
    canonical = json.dumps(
        {
            "session_id": session_id,
            "scenario_id": scenario_id,
            "participant_id": participant_id,
            "total_score": total_score,
            "actions": actions,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class DrillsLedger:
    """Durable, isolated command-drill store with idempotent actions and verifiable receipts."""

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
        tables = [DrillSessionRow.__table__, DrillActionRow.__table__, DrillReceiptRow.__table__]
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

    def start_session(self, *, scenario_id: str, participant_id: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        sid = f"DRL-{uuid.uuid4().hex[:10].upper()}"
        with self._lock, self._open_session() as session:
            session.add(
                DrillSessionRow(
                    session_id=sid,
                    scenario_id=scenario_id,
                    participant_id=participant_id,
                    status="ACTIVE",
                    started_at=now,
                )
            )
            session.commit()
        return {"session_id": sid, "scenario_id": scenario_id, "participant_id": participant_id, "status": "ACTIVE"}

    def record_action(
        self,
        *,
        session_id: str,
        idempotency_key: str,
        action_code: str,
        points: int,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            sess = session.get(DrillSessionRow, session_id)
            if sess is None:
                raise KeyError(f"Unknown drill session: {session_id}")
            if sess.status != "ACTIVE":
                raise ValueError("Cannot record actions on a completed drill session")
            existing = session.execute(
                select(DrillActionRow).where(
                    and_(
                        DrillActionRow.session_id == session_id,
                        DrillActionRow.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return {"duplicate": True, "action_code": existing.action_code, "points": existing.points}
            session.add(
                DrillActionRow(
                    session_id=session_id,
                    idempotency_key=idempotency_key,
                    action_code=action_code,
                    points=int(points),
                    recorded_at=now,
                )
            )
            session.commit()
            return {"duplicate": False, "action_code": action_code, "points": int(points)}

    def replay_score(self, session_id: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            sess = session.get(DrillSessionRow, session_id)
            if sess is None:
                raise KeyError(f"Unknown drill session: {session_id}")
            rows = session.execute(
                select(DrillActionRow)
                .where(DrillActionRow.session_id == session_id)
                .order_by(DrillActionRow.id.asc())
            ).scalars().all()
            actions = [{"idempotency_key": r.idempotency_key, "action_code": r.action_code, "points": r.points} for r in rows]
            total = sum(a["points"] for a in actions)
            digest = _compute_receipt_sha256(
                session_id=sess.session_id,
                scenario_id=sess.scenario_id,
                participant_id=sess.participant_id,
                actions=actions,
                total_score=total,
            )
            return {
                "session_id": sess.session_id,
                "scenario_id": sess.scenario_id,
                "participant_id": sess.participant_id,
                "total_score": total,
                "action_count": len(actions),
                "receipt_sha256": digest,
            }

    def finalize_session(self, session_id: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        replayed = self.replay_score(session_id)
        with self._lock, self._open_session() as session:
            sess = session.get(DrillSessionRow, session_id)
            assert sess is not None
            sess.status = "COMPLETED"
            sess.completed_at = now
            if session.get(DrillReceiptRow, session_id) is None:
                session.add(
                    DrillReceiptRow(
                        session_id=session_id,
                        scenario_id=replayed["scenario_id"],
                        participant_id=replayed["participant_id"],
                        total_score=replayed["total_score"],
                        action_count=replayed["action_count"],
                        receipt_sha256=replayed["receipt_sha256"],
                        issued_at=now,
                    )
                )
            session.commit()
        return {**replayed, "status": "COMPLETED", "issued_at": now.isoformat()}

    def verify_receipt(self, session_id: str) -> dict[str, Any]:
        replayed = self.replay_score(session_id)
        with self._lock, self._open_session() as session:
            receipt = session.get(DrillReceiptRow, session_id)
            if receipt is None:
                return {"verified": False, "reason": "receipt_missing"}
            return {
                "session_id": session_id,
                "stored_sha256": receipt.receipt_sha256,
                "recomputed_sha256": replayed["receipt_sha256"],
                "verified": receipt.receipt_sha256 == replayed["receipt_sha256"] and receipt.total_score == replayed["total_score"],
            }


drills_ledger = DrillsLedger()
