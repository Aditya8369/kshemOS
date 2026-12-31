"""Persistent adaptive SLA escalation engine, idempotent breach sweeper & shift-handoff ledger."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, create_engine, delete, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session
from app.services.sla_escalation_models import (
    SLAEscalationEventRow,
    SLAShiftHandoffRow,
    SLATrackerRow,
)

SLA_MINUTES: dict[str, int] = {
    "P0": 10,
    "P1": 30,
    "P2": 240,
}

_SEVERITY_TO_PRIORITY: dict[str, str] = {
    "critical": "P0",
    "high": "P1",
    "medium": "P2",
    "low": "P2",
    "P0": "P0",
    "P1": "P1",
    "P2": "P2",
}


def severity_to_sla_priority(severity: str) -> str:
    return _SEVERITY_TO_PRIORITY.get((severity or "").strip(), "P1")


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class SLAIncident:
    incident_id: str
    severity: str
    assigned_officer: str
    created_at: datetime
    due_at: datetime
    acknowledged: bool = False
    paused: bool = False
    escalation_level: int = 0


class SLAEscalationEngine:
    """Durable, multi-worker-safe SLA deadline tracker, idempotent escalator & handoff ledger."""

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
        tables = [SLATrackerRow.__table__, SLAEscalationEventRow.__table__, SLAShiftHandoffRow.__table__]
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

    @property
    def _incidents(self) -> dict[str, SLAIncident]:
        """Compatibility snapshot view of active trackers for legacy callers/tests."""
        with self._lock, self._open_session() as session:
            rows = session.execute(select(SLATrackerRow)).scalars().all()
            return {
                r.incident_id: SLAIncident(
                    incident_id=r.incident_id,
                    severity=r.severity,
                    assigned_officer=r.assigned_officer,
                    created_at=_ensure_utc(r.created_at),
                    due_at=_ensure_utc(r.due_at),
                    acknowledged=bool(r.acknowledged),
                    paused=bool(r.paused),
                    escalation_level=r.escalation_level,
                )
                for r in rows
            }

    def reset(self) -> None:
        with self._lock, self._open_session() as session:
            session.execute(delete(SLAEscalationEventRow))
            session.execute(delete(SLAShiftHandoffRow))
            session.execute(delete(SLATrackerRow))
            session.commit()

    def register_incident(
        self,
        *,
        incident_id: str,
        severity: str,
        assigned_officer: str,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        sev = severity_to_sla_priority(severity)
        minutes = SLA_MINUTES.get(sev, 60)
        created = _ensure_utc(created_at or datetime.now(timezone.utc))
        due = created + timedelta(minutes=minutes)
        with self._lock, self._open_session() as session:
            existing = session.get(SLATrackerRow, incident_id)
            if existing is None:
                session.add(
                    SLATrackerRow(
                        incident_id=incident_id,
                        severity=sev,
                        assigned_officer=assigned_officer,
                        created_at=created,
                        due_at=due,
                        acknowledged=False,
                        paused=False,
                        escalation_level=0,
                        version=1,
                    )
                )
            else:
                existing.severity = sev
                existing.assigned_officer = assigned_officer
                existing.created_at = created
                existing.due_at = due
                existing.version += 1
            session.commit()
        return {
            "incident_id": incident_id,
            "severity": sev,
            "assigned_officer": assigned_officer,
            "due_at": due.isoformat(),
        }

    def reprioritize(
        self,
        incident_id: str,
        *,
        severity: str,
        assigned_officer: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any] | None:
        with self._lock, self._open_session() as session:
            inc = session.get(SLATrackerRow, incident_id)
            if inc is None:
                session.commit()
                return self.register_incident(
                    incident_id=incident_id,
                    severity=severity,
                    assigned_officer=assigned_officer or "unassigned",
                )
            sev = severity_to_sla_priority(severity)
            if sev != inc.severity:
                inc.severity = sev
                inc.due_at = _ensure_utc(inc.created_at) + timedelta(minutes=SLA_MINUTES.get(sev, 60))
            if assigned_officer is not None and assigned_officer.strip():
                inc.assigned_officer = assigned_officer.strip()
            if status == "resolved":
                inc.paused = True
                inc.acknowledged = True
            elif status in {"triaged", "in_progress"}:
                inc.acknowledged = True
            inc.version += 1
            session.commit()
            return {
                "incident_id": inc.incident_id,
                "severity": inc.severity,
                "assigned_officer": inc.assigned_officer,
                "due_at": _ensure_utc(inc.due_at).isoformat(),
                "acknowledged": bool(inc.acknowledged),
                "paused": bool(inc.paused),
                "escalation_level": inc.escalation_level,
            }

    def acknowledge(self, incident_id: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            inc = session.get(SLATrackerRow, incident_id)
            if inc is None:
                raise KeyError(f"Unknown incident_id: {incident_id}")
            if not inc.acknowledged:
                inc.acknowledged = True
                inc.version += 1
                session.commit()
            return {"incident_id": incident_id, "acknowledged": True}

    def pause(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock, self._open_session() as session:
            inc = session.get(SLATrackerRow, incident_id)
            if inc is None:
                return None
            inc.paused = True
            inc.acknowledged = True
            inc.version += 1
            session.commit()
            return {"incident_id": incident_id, "paused": True}

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock, self._open_session() as session:
            inc = session.get(SLATrackerRow, incident_id)
            if inc is None:
                return None
            return {
                "incident_id": inc.incident_id,
                "severity": inc.severity,
                "assigned_officer": inc.assigned_officer,
                "created_at": _ensure_utc(inc.created_at).isoformat(),
                "due_at": _ensure_utc(inc.due_at).isoformat(),
                "acknowledged": bool(inc.acknowledged),
                "paused": bool(inc.paused),
                "escalation_level": inc.escalation_level,
            }

    def evaluate_escalations(self, now: datetime | None = None) -> dict[str, Any]:
        current = _ensure_utc(now or datetime.now(timezone.utc))
        escalated: list[dict[str, Any]] = []
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(SLATrackerRow).where(
                    and_(SLATrackerRow.acknowledged.is_(False), SLATrackerRow.paused.is_(False))
                )
            ).scalars().all()
            for inc in rows:
                due_at = _ensure_utc(inc.due_at)
                if current < due_at:
                    continue
                new_level = 2 if (current - due_at) >= timedelta(minutes=15) else 1
                target_role = "commander" if new_level >= 2 else "supervisor"
                # Deduplicate escalation events by unique (incident_id, escalation_level).
                exists = session.execute(
                    select(SLAEscalationEventRow.id).where(
                        and_(
                            SLAEscalationEventRow.incident_id == inc.incident_id,
                            SLAEscalationEventRow.escalation_level == new_level,
                        )
                    ).limit(1)
                ).first()
                if exists is not None:
                    continue
                inc.escalation_level = max(inc.escalation_level, new_level)
                inc.version += 1
                session.add(
                    SLAEscalationEventRow(
                        incident_id=inc.incident_id,
                        escalation_level=new_level,
                        target_role=target_role,
                        assigned_officer=inc.assigned_officer,
                        escalated_at=current,
                    )
                )
                escalated.append(
                    {
                        "incident_id": inc.incident_id,
                        "severity": inc.severity,
                        "assigned_officer": inc.assigned_officer,
                        "escalation_level": new_level,
                        "target_role": target_role,
                    }
                )
            session.commit()
        return {"evaluated_at": current.isoformat(), "escalated_count": len(escalated), "escalations": escalated}

    def list_escalation_events(self, incident_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            stmt = select(SLAEscalationEventRow).order_by(SLAEscalationEventRow.escalated_at.asc())
            if incident_id is not None:
                stmt = stmt.where(SLAEscalationEventRow.incident_id == incident_id)
            rows = session.execute(stmt).scalars().all()
            return [
                {
                    "incident_id": r.incident_id,
                    "escalation_level": r.escalation_level,
                    "target_role": r.target_role,
                    "assigned_officer": r.assigned_officer,
                    "escalated_at": _ensure_utc(r.escalated_at).isoformat(),
                }
                for r in rows
            ]

    def generate_shift_handoff(self, officer_id: str, now: datetime | None = None) -> dict[str, Any]:
        current = _ensure_utc(now or datetime.now(timezone.utc))
        open_cases: list[dict[str, Any]] = []
        breached_count = 0
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(SLATrackerRow).where(
                    and_(
                        SLATrackerRow.assigned_officer == officer_id,
                        SLATrackerRow.acknowledged.is_(False),
                        SLATrackerRow.paused.is_(False),
                    )
                )
            ).scalars().all()
            for inc in rows:
                due_at = _ensure_utc(inc.due_at)
                breached = current >= due_at
                if breached:
                    breached_count += 1
                open_cases.append(
                    {
                        "incident_id": inc.incident_id,
                        "severity": inc.severity,
                        "due_at": due_at.isoformat(),
                        "breached": breached,
                        "escalation_level": inc.escalation_level,
                    }
                )
            open_cases.sort(key=lambda c: (not c["breached"], c["due_at"]))
            handoff_id = f"HO-{uuid.uuid4().hex[:10].upper()}"
            session.add(
                SLAShiftHandoffRow(
                    handoff_id=handoff_id,
                    outgoing_officer=officer_id,
                    open_count=len(open_cases),
                    breached_count=breached_count,
                    status="PENDING",
                    created_at=current,
                )
            )
            session.commit()
        return {
            "handoff_id": handoff_id,
            "outgoing_officer": officer_id,
            "status": "PENDING",
            "generated_at": current.isoformat(),
            "open_count": len(open_cases),
            "breached_count": breached_count,
            "cases": open_cases,
        }

    def acknowledge_handoff(self, *, handoff_id: str, incoming_officer: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(SLAShiftHandoffRow, handoff_id)
            if row is None:
                raise KeyError(f"Unknown handoff_id: {handoff_id}")
            row.incoming_officer = incoming_officer
            row.status = "ACKNOWLEDGED"
            row.acknowledged_at = now
            session.commit()
            return {
                "handoff_id": row.handoff_id,
                "outgoing_officer": row.outgoing_officer,
                "incoming_officer": row.incoming_officer,
                "status": row.status,
                "acknowledged_at": now.isoformat(),
            }


sla_engine = SLAEscalationEngine()
