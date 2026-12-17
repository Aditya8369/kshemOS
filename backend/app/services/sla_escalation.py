"""Adaptive SLA escalation engine and automated cyber-cell shift handoff."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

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
    """Tracks priority-weighted SLA deadlines, escalates breaches, and builds shift handoffs."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._incidents: dict[str, SLAIncident] = {}

    def reset(self) -> None:
        with self._lock:
            self._incidents.clear()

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
        created = created_at or datetime.now(timezone.utc)
        due = created + timedelta(minutes=minutes)
        inc = SLAIncident(
            incident_id=incident_id,
            severity=sev,
            assigned_officer=assigned_officer,
            created_at=created,
            due_at=due,
        )
        with self._lock:
            self._incidents[incident_id] = inc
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
        """Update SLA priority/deadline or pause when an incident updates/resolves."""
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                return self.register_incident(
                    incident_id=incident_id,
                    severity=severity,
                    assigned_officer=assigned_officer or "unassigned",
                )
            sev = severity_to_sla_priority(severity)
            if sev != inc.severity:
                inc.severity = sev
                inc.due_at = inc.created_at + timedelta(minutes=SLA_MINUTES.get(sev, 60))
            if assigned_officer is not None and assigned_officer.strip():
                inc.assigned_officer = assigned_officer.strip()
            if status == "resolved":
                inc.paused = True
                inc.acknowledged = True
            elif status in {"triaged", "in_progress"}:
                inc.acknowledged = True
            return {
                "incident_id": inc.incident_id,
                "severity": inc.severity,
                "assigned_officer": inc.assigned_officer,
                "due_at": inc.due_at.isoformat(),
                "acknowledged": inc.acknowledged,
                "paused": inc.paused,
                "escalation_level": inc.escalation_level,
            }

    def acknowledge(self, incident_id: str) -> dict[str, Any]:
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                raise KeyError(f"Unknown incident_id: {incident_id}")
            inc.acknowledged = True
            return {"incident_id": incident_id, "acknowledged": True}

    def pause(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                return None
            inc.paused = True
            inc.acknowledged = True
            return {"incident_id": incident_id, "paused": True}

    def get_incident(self, incident_id: str) -> dict[str, Any] | None:
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                return None
            return {
                "incident_id": inc.incident_id,
                "severity": inc.severity,
                "assigned_officer": inc.assigned_officer,
                "created_at": inc.created_at.isoformat(),
                "due_at": inc.due_at.isoformat(),
                "acknowledged": inc.acknowledged,
                "paused": inc.paused,
                "escalation_level": inc.escalation_level,
            }

    def evaluate_escalations(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now(timezone.utc)
        escalated: list[dict[str, Any]] = []
        with self._lock:
            for inc in self._incidents.values():
                if inc.acknowledged or inc.paused:
                    continue
                if current >= inc.due_at:
                    inc.escalation_level = max(inc.escalation_level, 1)
                    if (current - inc.due_at) >= timedelta(minutes=15):
                        inc.escalation_level = 2
                    escalated.append(
                        {
                            "incident_id": inc.incident_id,
                            "severity": inc.severity,
                            "assigned_officer": inc.assigned_officer,
                            "escalation_level": inc.escalation_level,
                            "target_role": "commander" if inc.escalation_level >= 2 else "supervisor",
                        }
                    )
        return {"evaluated_at": current.isoformat(), "escalated_count": len(escalated), "escalations": escalated}

    def generate_shift_handoff(self, officer_id: str, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now(timezone.utc)
        open_cases: list[dict[str, Any]] = []
        breached_count = 0
        with self._lock:
            for inc in self._incidents.values():
                if inc.assigned_officer != officer_id or inc.acknowledged or inc.paused:
                    continue
                breached = current >= inc.due_at
                if breached:
                    breached_count += 1
                open_cases.append(
                    {
                        "incident_id": inc.incident_id,
                        "severity": inc.severity,
                        "due_at": inc.due_at.isoformat(),
                        "breached": breached,
                        "escalation_level": inc.escalation_level,
                    }
                )
        open_cases.sort(key=lambda c: (not c["breached"], c["due_at"]))
        return {
            "outgoing_officer": officer_id,
            "generated_at": current.isoformat(),
            "open_count": len(open_cases),
            "breached_count": breached_count,
            "cases": open_cases,
        }


sla_engine = SLAEscalationEngine()
