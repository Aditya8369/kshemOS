"""Anti-differencing k-anonymity privacy budget, canonical grid snapping & advisory lifecycle ledger."""

from __future__ import annotations

import math
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Index, Integer, String, and_, create_engine, func, select
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker

from app.services.persistence import Base, get_session


class PrivacyBudgetExceededError(Exception):
    """Raised when a client exceeds the sliding-window spatial query budget."""


class PIILeakageError(ValueError):
    """Raised when an advisory payload contains prohibited victim PII patterns."""


class InvalidAdvisoryTransitionError(ValueError):
    """Raised when an advisory attempts an illegal lifecycle state transition."""


class MeshAdvisoryLedgerRow(Base):
    __tablename__ = "mesh_advisory_ledger"
    __table_args__ = (Index("ix_mesh_advisory_ledger_adv", "advisory_id", "version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    advisory_id: Mapped[str] = mapped_column(String(128), nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    transitioned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MeshPrivacyBudgetRow(Base):
    __tablename__ = "mesh_privacy_budget_events"
    __table_args__ = (Index("ix_mesh_privacy_budget_lookup", "client_id", "queried_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(128), nullable=False)
    cell_key: Mapped[str] = mapped_column(String(64), nullable=False)
    queried_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


ALLOWED_TRANSITIONS: dict[Optional[str], set[str]] = {
    None: {"DRAFTED_PENDING_APPROVAL"},
    "DRAFTED_PENDING_APPROVAL": {"PUBLISHED_ACTIVE", "DISMISSED"},
    "PUBLISHED_ACTIVE": {"EXPIRED", "DISMISSED"},
    "DISMISSED": set(),
    "EXPIRED": set(),
}

_PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("phone", re.compile(r"(?:\+91[\s-]?)?[6-9]\d{9}\b")),
    ("upi", re.compile(r"\b[a-zA-Z0-9._-]{2,}@(?:okaxis|okicici|oksbi|okhdfcbank|ybl|paytm|upi)\b", re.I)),
    ("aadhaar", re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
]


def snap_to_canonical_cell(lat: float, lng: float, cell_size_deg: float = 0.05) -> str:
    """Snap arbitrary coordinates to a fixed canonical grid cell to defeat shift-differencing attacks."""
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        raise ValueError("Coordinates out of bounds")
    cell_lat = math.floor(lat / cell_size_deg) * cell_size_deg
    cell_lng = math.floor(lng / cell_size_deg) * cell_size_deg
    return f"CELL:{cell_lat:.2f}:{cell_lng:.2f}"


def bucket_complaint_count(count: int, k_threshold: int = 3) -> str:
    """Coarsen exact counts into k-anonymous buckets so N+1 - N differencing cannot isolate victims."""
    if count < k_threshold:
        return "SUPPRESSED"
    if count <= 5:
        return "3-5"
    if count <= 10:
        return "6-10"
    return "10+"


def validate_zero_pii(text: str) -> None:
    """Reject any advisory text embedding phone numbers, UPI handles, Aadhaar, or PAN identifiers."""
    for label, pattern in _PII_PATTERNS:
        if pattern.search(text or ""):
            raise PIILeakageError(f"Advisory payload rejected: detected potential PII ({label})")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class RegionalThreatMeshPrivacyService:
    """Durable anti-differencing privacy budget & advisory state-transition ledger."""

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
        tables = [MeshAdvisoryLedgerRow.__table__, MeshPrivacyBudgetRow.__table__]
        if self._engine is not None:
            Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True
            return
        if not self._schema_ready:
            with self._lock:
                if not self._schema_ready:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                    self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    def consume_query_budget(
        self,
        *,
        client_id: str,
        cell_key: str,
        max_queries: int = 20,
        window_seconds: int = 60,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        current = _ensure_utc(now or datetime.now(timezone.utc))
        cutoff = current - timedelta(seconds=max(1, window_seconds))
        with self._lock, self._open_session() as session:
            count = session.execute(
                select(func.count(MeshPrivacyBudgetRow.id)).where(
                    and_(
                        MeshPrivacyBudgetRow.client_id == client_id,
                        MeshPrivacyBudgetRow.queried_at >= cutoff,
                    )
                )
            ).scalar_one()
            if count >= max_queries:
                raise PrivacyBudgetExceededError(
                    f"Spatial query privacy budget exceeded ({max_queries} per {window_seconds}s)"
                )
            session.add(
                MeshPrivacyBudgetRow(
                    client_id=client_id,
                    cell_key=cell_key,
                    queried_at=current,
                )
            )
            session.commit()
            return {"client_id": client_id, "cell_key": cell_key, "remaining": max(0, max_queries - count - 1)}

    def record_advisory_transition(
        self,
        *,
        advisory_id: str,
        to_status: str,
        actor_id: str = "system",
        expected_from_status: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        current = _ensure_utc(now or datetime.now(timezone.utc))
        with self._lock, self._open_session() as session:
            latest = session.execute(
                select(MeshAdvisoryLedgerRow)
                .where(MeshAdvisoryLedgerRow.advisory_id == advisory_id)
                .order_by(MeshAdvisoryLedgerRow.version.desc())
                .limit(1)
            ).scalar_one_or_none()
            current_status = latest.to_status if latest is not None else None
            next_version = (latest.version + 1) if latest is not None else 1

            if expected_from_status is not None and current_status != expected_from_status:
                raise InvalidAdvisoryTransitionError(
                    f"Conflict: expected status {expected_from_status}, actual {current_status}"
                )
            allowed = ALLOWED_TRANSITIONS.get(current_status, set())
            if to_status not in allowed:
                raise InvalidAdvisoryTransitionError(
                    f"Illegal advisory transition {current_status} -> {to_status}"
                )

            row = MeshAdvisoryLedgerRow(
                advisory_id=advisory_id,
                from_status=current_status,
                to_status=to_status,
                actor_id=actor_id,
                version=next_version,
                transitioned_at=current,
            )
            session.add(row)
            session.commit()
            return {
                "advisory_id": advisory_id,
                "from_status": current_status,
                "to_status": to_status,
                "actor_id": actor_id,
                "version": next_version,
                "transitioned_at": current.isoformat(),
            }

    def get_advisory_audit(self, advisory_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(MeshAdvisoryLedgerRow)
                .where(MeshAdvisoryLedgerRow.advisory_id == advisory_id)
                .order_by(MeshAdvisoryLedgerRow.version.asc())
            ).scalars().all()
            return [
                {
                    "advisory_id": r.advisory_id,
                    "from_status": r.from_status,
                    "to_status": r.to_status,
                    "actor_id": r.actor_id,
                    "version": r.version,
                    "transitioned_at": _ensure_utc(r.transitioned_at).isoformat(),
                }
                for r in rows
            ]


regional_threat_mesh_privacy_service = RegionalThreatMeshPrivacyService()
