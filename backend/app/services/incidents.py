"""Incident lifecycle with in-memory and PostgreSQL persistence."""

from __future__ import annotations

from datetime import datetime, timezone
import itertools
import threading
import time
from typing import Any

from sqlalchemy import delete, select

from app.services import idempotency, incident_event_bridge
from app.services.incident_notifications import dispatch_incident_notifications
from app.services.persistence import (
    IDCounter,
    IncidentDomainEventRecord,
    IncidentRecord,
    StaffingRecord,
    SyncOperationRecord,
    get_session,
    next_id,
    persistence_backend,
)
from app.services.scam_detection import analyze_transcript

REGIONS = ["North Zone", "South Zone", "East Zone", "West Zone", "Central Zone"]
UNSPECIFIED_REGION = "Unspecified"

SEVERITIES = ["critical", "high", "medium", "low"]
STATUSES = ["new", "triaged", "in_progress", "escalated", "resolved"]
LIFECYCLE_STATES = ["open", "under_investigation", "resolved", "archived"]

ALERT_LIFECYCLE_TRANSITIONS = {
    "new": {"acknowledged", "false_positive"},
    "acknowledged": {"investigating", "escalated", "resolved", "false_positive"},
    "investigating": {"escalated", "resolved", "false_positive"},
    "escalated": {"investigating", "resolved", "false_positive"},
    "resolved": set(),
    "false_positive": set(),
}


LIFECYCLE_TRANSITIONS: dict[str, set[str]] = {
    "open": {"under_investigation"},
    "under_investigation": {"resolved"},
    "resolved": {"archived"},
    "archived": {"under_investigation"},
}

TITLE_MAX_LENGTH = 80

_lock = threading.Lock()
_incident_id_counter = itertools.count(1)
_incidents: dict[str, dict[str, Any]] = {}
_staffing: dict[str, int] = {region: 0 for region in REGIONS}

_SAMPLE_EVIDENCE_INCIDENTS = (
    {
        "id": "INC-0001",
        "report_id": "CASE-2026-DELHI-01",
        "title": "Digital Arrest Extortion Scheme - Fake CBI/Police Video Warrant",
        "description": (
            "Victim coerced during 6-hour video interrogation by scammer posing "
            "as DCP Rathore claiming seizure of narcotics in parcel."
        ),
        "category": "digital_arrest",
        "region": "Central Zone",
        "severity": "critical",
    },
    {
        "id": "INC-0002",
        "report_id": "CASE-2026-DELHI-02",
        "title": "SBI NetBanking Credential Phishing & KYC Smishing",
        "description": (
            "SMS smishing targeting senior citizens with fake YONO APK download "
            "links and live OTP exfiltration."
        ),
        "category": "scam_call",
        "region": "East Zone",
        "severity": "high",
    },
    {
        "id": "INC-EVIDENCE-DELHI-01",
        "report_id": "CASE-2026-DELHI-01",
        "title": "Delhi digital arrest and financial fraud evidence",
        "description": (
            "Investigation of digital arrest impersonation and related financial fraud."
        ),
        "category": "digital_arrest",
        "region": "Central Zone",
        "severity": "critical",
    },
    {
        "id": "INC-EVIDENCE-NCR-02",
        "report_id": "CASE-2026-NCR-02",
        "title": "NCR counterfeit currency evidence",
        "description": (
            "Investigation of counterfeit currency seized during a field operation."
        ),
        "category": "counterfeit_currency",
        "region": "North Zone",
        "severity": "high",
    },
)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _is_postgres() -> bool:
    return persistence_backend() == "postgres"


def _normalize_incident_payload(payload: dict[str, Any]) -> dict[str, Any]:
    item = dict(payload)
    item.setdefault("lifecycle_state", "open")
    item.setdefault("lifecycle_history", [])
    item.setdefault("alert_lifecycle_state", "new")
    item.setdefault("alert_lifecycle_history", [])
    item.setdefault("notes", [])
    item.setdefault("handoffs", [])
    item.setdefault("version", 1)
    return item


def seed_sample_evidence_incidents() -> None:
    """Register the explicit, jurisdiction-scoped incidents that own sample evidence."""
    now = _now_ms()
    with _lock:
        for sample in _SAMPLE_EVIDENCE_INCIDENTS:
            v_alert = None
            try:
                from app.services import voice_fingerprint

                v_alert = voice_fingerprint.get_incident_voiceprint_alert(sample["id"])
            except Exception:
                pass

            _incidents.setdefault(
                sample["id"],
                {
                    **sample,
                    "severity": sample.get("severity", "medium"),
                    "previous_severity": None,
                    "status": "in_progress",
                    "lifecycle_state": "under_investigation",
                    "lifecycle_history": [],
                    "assigned_to": "INSP-VERMA-771" if "0001" in sample["id"] else None,
                    "linked_account": (
                        "ACC-1002"
                        if "delhi" in sample["id"].lower() or "0001" in sample["id"]
                        else None
                    ),
                    "opened_at": now - 7200000,
                    "first_response_at": None,
                    "resolved_at": None,
                    "updated_at": now,
                    "version": 1,
                    "notes": [],
                    "voiceprint_match": v_alert,
                },
            )


seed_sample_evidence_incidents()


def _get_incident(incident_id: str) -> dict[str, Any] | None:
    if _is_postgres():
        with get_session() as session:
            record = session.get(IncidentRecord, incident_id)
            return _normalize_incident_payload(record.payload) if record else None

    with _lock:
        found = _incidents.get(incident_id)
        return _normalize_incident_payload(found) if found is not None else None


def find_incident(incident_id: str) -> dict[str, Any] | None:
    return _get_incident(incident_id)


def get_incident(incident_id: str) -> dict[str, Any] | None:
    """Fetch a single incident across Postgres/SQLite or in-memory backends."""
    return _get_incident(incident_id)


def get_incidents_by_id(incident_ids: set[str]) -> dict[str, dict[str, Any]]:
    """Read only existing incidents needed for batch authorization."""
    if not incident_ids:
        return {}

    if _is_postgres():
        ids = sorted(incident_ids)
        found: dict[str, dict[str, Any]] = {}
        chunk_size = 500
        with get_session() as session:
            for start in range(0, len(ids), chunk_size):
                query = select(IncidentRecord.id, IncidentRecord.payload).where(
                    IncidentRecord.id.in_(ids[start : start + chunk_size])
                )
                for incident_id, payload in session.execute(query):
                    found[incident_id] = _normalize_incident_payload(payload)
        return found

    with _lock:
        return {
            key: _normalize_incident_payload(_incidents[key])
            for key in incident_ids
            if key in _incidents
        }


def derive_title(description: str) -> str:
    text = " ".join(description.split())
    first_sentence = text.split(". ")[0]

    if len(first_sentence) <= TITLE_MAX_LENGTH:
        return first_sentence or "Untitled report"

    return first_sentence[: TITLE_MAX_LENGTH - 1].rstrip() + "…"


def create_incident(
    *,
    category: str,
    description: str,
    region: str | None = None,
    report_id: str | None = None,
    linked_account: str | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    global _incident_id_counter

    now = now if now is not None else _now_ms()

    risk_band = analyze_transcript(description)["risk_band"]
    severity = risk_band if risk_band in SEVERITIES else "low"
    normalized_region = region if region in REGIONS else UNSPECIFIED_REGION

    if _is_postgres():
        incident_id = next_id("incident", "INC")

        incident = {
            "id": incident_id,
            "report_id": report_id,
            "title": derive_title(description),
            "description": description,
            "category": category,
            "severity": severity,
            "previous_severity": None,
            "region": normalized_region,
            "status": "new",
            "lifecycle_state": "open",
            "lifecycle_history": [],
            "assigned_to": None,
            "linked_account": linked_account or None,
            "opened_at": now,
            "first_response_at": None,
            "resolved_at": None,
            "updated_at": now,
            "version": 1,
            "notes": [],
        }

        with get_session() as session:
            session.add(
                IncidentRecord(
                    id=incident_id,
                    report_id=report_id,
                    payload=incident,
                    opened_at=now,
                    updated_at=now,
                )
            )
            incident_event_bridge.record_outbox_in_session(
                session,
                channel=f"region:{incident['region']}",
                event_type="incident.created",
                incident_id=incident_id,
                payload={
                    "event_type": "incident.created",
                    "incident_id": incident_id,
                    "region": incident["region"],
                    "severity": incident["severity"],
                    "status": incident["status"],
                    "lifecycle_state": incident["lifecycle_state"],
                    "version": incident["version"],
                },
                created_at=now,
            )
            session.commit()
    else:
        with _lock:
            incident_id = f"INC-{next(_incident_id_counter):04d}"

            incident = {
                "id": incident_id,
                "report_id": report_id,
                "title": derive_title(description),
                "description": description,
                "category": category,
                "severity": severity,
                "previous_severity": None,
                "region": normalized_region,
                "status": "new",
                "lifecycle_state": "open",
                "lifecycle_history": [],
                "assigned_to": None,
                "linked_account": linked_account or None,
                "opened_at": now,
                "first_response_at": None,
                "resolved_at": None,
                "updated_at": now,
                "version": 1,
                "notes": [],
            }

            _incidents[incident_id] = incident

    if severity == "critical":
        try:
            dispatch_incident_notifications(incident, "escalation", now=now)
        except Exception:
            pass

    try:
        incident_event_bridge.on_incident_created(
            incident,
            outbox_recorded=_is_postgres(),
        )
    except Exception:
        pass

    return dict(incident)


def apply_update(
    incident: dict[str, Any],
    changes: dict[str, Any],
    now: int,
) -> dict[str, Any]:
    updated = dict(incident)

    if "severity" in changes and changes["severity"] != incident["severity"]:
        updated["previous_severity"] = incident["severity"]
        updated["severity"] = changes["severity"]

    if "assigned_to" in changes:
        updated["assigned_to"] = (changes["assigned_to"] or "").strip() or None

    if "linked_account" in changes:
        updated["linked_account"] = (changes["linked_account"] or "").strip().upper() or None

    if "status" in changes:
        updated["status"] = changes["status"]
        updated["resolved_at"] = (
            incident.get("resolved_at") or now
            if changes["status"] == "resolved"
            else None
        )

    if "notes" in changes and changes["notes"]:
        note_text = str(changes["notes"]).strip()
        if note_text:
            existing = list(incident.get("notes") or [])
            existing.append(note_text)
            updated["notes"] = existing

    if changes.get("handoff"):
        handoff = dict(changes["handoff"])
        handoff["status"] = incident.get("status")
        handoff["severity"] = incident.get("severity")
        handoff["created_at"] = now
        updated["handoffs"] = [
            *incident.get("handoffs", []),
            handoff,
        ]

    if updated.get("first_response_at") is None and (
        updated.get("assigned_to") or updated.get("status") != "new"
    ):
        updated["first_response_at"] = now

    updated["version"] = incident.get("version", 1) + 1
    updated["updated_at"] = now

    return updated


def _version_conflict(
    incident: dict[str, Any],
    changes: dict[str, Any],
    expected_version: int,
) -> dict[str, Any]:
    conflicting_fields = [
        key
        for key, value in changes.items()
        if key not in ("expected_version", "force", "notes")
        and key in incident
        and incident[key] != value
    ]

    return {
        "conflict": True,
        "server_incident": dict(incident),
        "expected_version": expected_version,
        "current_version": incident.get("version", 1),
        "conflicting_fields": conflicting_fields,
    }


def _dispatch_update_notifications(
    old_incident: dict[str, Any],
    updated_incident: dict[str, Any],
    now: int,
) -> None:
    old_assigned = old_incident.get("assigned_to")
    old_status = old_incident.get("status")
    old_severity = old_incident.get("severity")

    new_assigned = updated_incident.get("assigned_to")
    new_status = updated_incident.get("status")
    new_severity = updated_incident.get("severity")

    try:
        if new_assigned and new_assigned != old_assigned:
            if not old_assigned:
                dispatch_incident_notifications(updated_incident, "assignment", now=now)
            else:
                dispatch_incident_notifications(
                    updated_incident,
                    "reassignment",
                    previous_assigned_to=old_assigned,
                    now=now,
                )

        if new_status == "escalated" and old_status != "escalated":
            dispatch_incident_notifications(updated_incident, "escalation", now=now)

        if new_severity == "critical" and old_severity != "critical":
            dispatch_incident_notifications(updated_incident, "supervisor_review", now=now)
    except Exception:
        pass


def update_incident(
    incident_id: str,
    changes: dict[str, Any],
    now: int | None = None,
    expected_version: int | None = None,
    force: bool = False,
) -> dict[str, Any] | None:
    now = now if now is not None else _now_ms()

    cleaned_changes = {
        key: value
        for key, value in changes.items()
        if key not in ("expected_version", "force")
    }

    if _is_postgres():
        with get_session() as session:
            record = session.execute(
                select(IncidentRecord)
                .where(IncidentRecord.id == incident_id)
                .with_for_update()
            ).scalar_one_or_none()

            if record is None:
                return None

            incident = _normalize_incident_payload(record.payload)
            if incident.get("lifecycle_state", "open") == "archived":
                raise ValueError("Archived investigations are read-only")

            current_version = incident.get("version", 1)
            if (
                expected_version is not None
                and not force
                and current_version != expected_version
            ):
                return _version_conflict(incident, changes, expected_version)

            updated = apply_update(incident, cleaned_changes, now)

            record.payload = updated
            record.updated_at = now
            incident_event_bridge.record_outbox_in_session(
                session,
                channel=f"region:{updated['region']}",
                event_type="incident.updated",
                incident_id=incident_id,
                payload={
                    "event_type": "incident.updated",
                    "incident_id": incident_id,
                    "region": updated["region"],
                    "previous_severity": incident.get("severity"),
                    "severity": updated.get("severity"),
                    "previous_status": incident.get("status"),
                    "status": updated.get("status"),
                    "version": updated.get("version", 1),
                },
                created_at=now,
            )
            session.commit()
    else:
        with _lock:
            raw_incident = _incidents.get(incident_id)
            if raw_incident is None:
                return None

            incident = _normalize_incident_payload(raw_incident)
            if incident.get("lifecycle_state", "open") == "archived":
                raise ValueError("Archived investigations are read-only")

            current_version = incident.get("version", 1)
            if (
                expected_version is not None
                and not force
                and current_version != expected_version
            ):
                return _version_conflict(incident, changes, expected_version)

            updated = apply_update(incident, cleaned_changes, now)
            _incidents[incident_id] = updated

    _dispatch_update_notifications(incident, updated, now)

    try:
        incident_event_bridge.on_incident_updated(
            incident,
            updated,
            outbox_recorded=_is_postgres(),
        )
    except Exception:
        pass

    # Keep an existing automated assessment synchronized with incident changes.
    try:
        existing_triage = updated.get("triage")
        if existing_triage:
            from app.services import incident_risk_scoring

            factors = existing_triage.get("factors") or {}
            assessment = incident_risk_scoring.score_incident(
                updated,
                factors,
                now_ms=now,
            )
            previous_severity = existing_triage.get("calculated_severity")
            history = list(existing_triage.get("history", []))
            history.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "previous_severity": previous_severity,
                    "new_severity": assessment["calculated_severity"],
                    "updated_by": "SYSTEM_AUTO_RECALCULATION",
                    "action_type": "AUTOMATED_RECALCULATION",
                    "reason": "; ".join(assessment["rationale"]),
                    "risk_score": assessment["risk_score"],
                }
            )

            updated_triage = {
                **existing_triage,
                **assessment,
                "auto_calculated_severity": assessment["calculated_severity"],
                "calculated_severity": assessment["calculated_severity"],
                "current_severity": (
                    existing_triage.get("current_severity")
                    if existing_triage.get("is_overridden")
                    else assessment["calculated_severity"]
                ),
                "confidence": round((4 - len(assessment["missing_factors"])) / 4, 2),
                "history": history,
            }
            save_triage_record(incident_id, updated_triage)
            updated["triage"] = updated_triage
    except Exception:
        pass

    return dict(updated)


def transition_investigation_lifecycle(
    incident_id: str,
    target_state: str,
    *,
    actor_id: str,
    actor_role: str,
    reason: str | None = None,
    now: int | None = None,
) -> dict[str, Any] | None:
    """Validate and persist an investigation lifecycle transition."""
    if target_state not in LIFECYCLE_TRANSITIONS:
        raise ValueError("Unknown investigation lifecycle state")

    timestamp = now if now is not None else _now_ms()

    def apply(current: dict[str, Any]) -> dict[str, Any]:
        normalized = _normalize_incident_payload(current)
        previous = normalized.get("lifecycle_state", "open")
        if target_state not in LIFECYCLE_TRANSITIONS.get(previous, set()):
            raise ValueError(f"Invalid lifecycle transition: {previous} -> {target_state}")

        if previous == "archived":
            if actor_role != "admin":
                raise PermissionError("Only administrators may reopen archived investigations")
            if not reason or not reason.strip():
                raise ValueError("A reason is required to reopen an archived investigation")

        history = list(normalized.get("lifecycle_history", []))
        history.append(
            {
                "from_state": previous,
                "to_state": target_state,
                "actor_id": actor_id,
                "actor_role": actor_role,
                "timestamp": timestamp,
                "reason": reason.strip() if reason else None,
            }
        )
        return {
            **normalized,
            "lifecycle_state": target_state,
            "lifecycle_history": history,
            "updated_at": timestamp,
            "version": normalized.get("version", 1) + 1,
        }

    if _is_postgres():
        with get_session() as session:
            record = session.execute(
                select(IncidentRecord)
                .where(IncidentRecord.id == incident_id)
                .with_for_update()
            ).scalar_one_or_none()
            if record is None:
                return None

            previous_payload = _normalize_incident_payload(record.payload)
            updated = apply(previous_payload)
            record.payload = updated
            record.updated_at = timestamp
            incident_event_bridge.record_outbox_in_session(
                session,
                channel=f"region:{updated['region']}",
                event_type="incident.lifecycle_transitioned",
                incident_id=incident_id,
                payload={
                    "event_type": "incident.lifecycle_transitioned",
                    "incident_id": incident_id,
                    "region": updated["region"],
                    "from_state": previous_payload.get("lifecycle_state", "open"),
                    "to_state": target_state,
                    "actor_id": actor_id,
                    "actor_role": actor_role,
                    "version": updated.get("version", 1),
                },
                created_at=timestamp,
            )
            session.commit()
            return dict(updated)

    with _lock:
        current = _incidents.get(incident_id)
        if current is None:
            return None
        updated = apply(current)
        _incidents[incident_id] = updated
        return dict(updated)



def transition_alert_lifecycle(
    incident_id: str,
    target_state: str,
    *,
    actor_id: str,
    actor_role: str,
    notes: str | None = None,
    now: int | None = None,
) -> dict[str, Any] | None:
    """Validate and persist an alert lifecycle transition."""
    if target_state not in ALERT_LIFECYCLE_TRANSITIONS:
        raise ValueError("Unknown alert lifecycle state")

    if target_state in {"resolved", "false_positive"} and not (
        notes and notes.strip()
    ):
        raise ValueError("Resolution notes are required to close an alert")

    timestamp = now if now is not None else _now_ms()

    def apply(current: dict[str, Any]) -> dict[str, Any]:
        normalized = _normalize_incident_payload(current)
        previous = normalized.get("alert_lifecycle_state", "new")

        if target_state not in ALERT_LIFECYCLE_TRANSITIONS.get(previous, set()):
            raise ValueError(
                f"Invalid alert lifecycle transition: {previous} -> {target_state}"
            )

        history = list(normalized.get("alert_lifecycle_history", []))
        history.append({
            "from_state": previous,
            "to_state": target_state,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "timestamp": timestamp,
            "notes": notes.strip() if notes else None,
        })

        return {
            **normalized,
            "alert_lifecycle_state": target_state,
            "alert_lifecycle_history": history,
            "updated_at": timestamp,
            "version": normalized.get("version", 1) + 1,
        }

    if _is_postgres():
        with get_session() as session:
            record = session.execute(
                select(IncidentRecord)
                .where(IncidentRecord.id == incident_id)
                .with_for_update()
            ).scalar_one_or_none()

            if record is None:
                return None

            updated = apply(record.payload)
            record.payload = updated
            record.updated_at = timestamp
            session.commit()
            return dict(updated)

    with _lock:
        current = _incidents.get(incident_id)
        if current is None:
            return None

        updated = apply(current)
        _incidents[incident_id] = updated
        return dict(updated)


def merge_crdt_fields(
    incident_id: str,
    *,
    direct_changes: dict[str, Any],
    extra_fields: dict[str, Any],
    conflicts: list[dict[str, Any]],
    now: int | None = None,
) -> dict[str, Any] | None:
    """Persist CRDT-converged fields and semantic conflict metadata into the canonical incident."""
    ts = now if now is not None else _now_ms()
    if _is_postgres():
        with get_session() as session:
            record = session.execute(
                select(IncidentRecord)
                .where(IncidentRecord.id == incident_id)
                .with_for_update()
            ).scalar_one_or_none()
            if record is None:
                return None
            current = _normalize_incident_payload(record.payload)
            if current.get("lifecycle_state", "open") == "archived":
                raise ValueError("Archived investigations are read-only")
            updated = apply_update(current, direct_changes, ts) if direct_changes else dict(current)
            if extra_fields:
                updated.update(extra_fields)
            if conflicts:
                updated["open_conflicts"] = list(conflicts)
            if not direct_changes:
                updated["version"] = current.get("version", 1) + 1
                updated["updated_at"] = ts
            record.payload = updated
            record.updated_at = ts
            session.commit()
            return dict(updated)

    with _lock:
        raw_current = _incidents.get(incident_id)
        if raw_current is None:
            return None
        current = _normalize_incident_payload(raw_current)
        if current.get("lifecycle_state", "open") == "archived":
            raise ValueError("Archived investigations are read-only")
        updated = apply_update(current, direct_changes, ts) if direct_changes else dict(current)
        if extra_fields:
            updated.update(extra_fields)
        if conflicts:
            updated["open_conflicts"] = list(conflicts)
        if not direct_changes:
            updated["version"] = current.get("version", 1) + 1
            updated["updated_at"] = ts
        _incidents[incident_id] = updated
        return dict(updated)


def create_incident_idempotent(
    payload: dict[str, Any],
    subject: str | None = None,
    operation_id: str | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    """Create an incident once per (subject, operation_id)."""
    with idempotency.operation_lock(subject, operation_id):
        stored = idempotency.get_result(subject, operation_id)
        if stored is not None:
            return {**stored, "replayed": True}

        create_payload = dict(payload)
        create_payload.pop("operation_id", None)

        incident = create_incident(**create_payload, now=now)

        result = {
            "status": "applied",
            "incident": incident,
            "server_incident": None,
            "conflicting_fields": None,
            "error": None,
        }

        idempotency.record_result(subject, operation_id, result)
        return {**result, "replayed": False}


def update_incident_idempotent(
    incident_id: str,
    changes: dict[str, Any],
    subject: str | None = None,
    operation_id: str | None = None,
    expected_version: int | None = None,
    force: bool = False,
    now: int | None = None,
) -> dict[str, Any]:
    """Apply an incident update once per (subject, operation_id)."""
    with idempotency.operation_lock(subject, operation_id):
        stored = idempotency.get_result(subject, operation_id)
        if stored is not None:
            return {**stored, "replayed": True}

        result_raw = update_incident(
            incident_id,
            changes,
            now=now,
            expected_version=expected_version,
            force=force,
        )

        if result_raw is None:
            return {
                "status": "failed",
                "incident": None,
                "server_incident": None,
                "conflicting_fields": None,
                "error": f"Incident {incident_id} not found on server",
                "replayed": False,
            }

        if result_raw.get("conflict"):
            result = {
                "status": "conflict",
                "incident": None,
                "server_incident": result_raw["server_incident"],
                "conflicting_fields": result_raw["conflicting_fields"],
                "expected_version": result_raw["expected_version"],
                "current_version": result_raw["current_version"],
                "error": (
                    f"Server has newer version "
                    f"(v{result_raw['current_version']}) than field expected "
                    f"(v{result_raw['expected_version']})"
                ),
            }
        else:
            result = {
                "status": "applied",
                "incident": result_raw,
                "server_incident": None,
                "conflicting_fields": None,
                "error": None,
            }

        idempotency.record_result(subject, operation_id, result)
        return {**result, "replayed": False}


def _item_sort_key(indexed_item: tuple[int, dict[str, Any]]) -> tuple[float, int]:
    index, item = indexed_item
    timestamp = item.get("client_timestamp")
    return (
        float(timestamp) if timestamp is not None else float("inf"),
        index,
    )


def sync_queue_items(
    items: list[dict[str, Any]],
    subject: str | None = None,
) -> dict[str, Any]:
    """Apply an offline batch in field-authoring order."""
    now = _now_ms()
    results = []
    applied = 0
    conflicts = 0
    failed = 0
    replayed = 0

    local_to_server: dict[str, str] = {}

    ordered_items = [
        item
        for _, item in sorted(
            list(enumerate(items)),
            key=_item_sort_key,
        )
    ]

    for item in ordered_items:
        queue_id = item.get("queue_id", "")
        operation_id = item.get("operation_id") or queue_id or None
        action = item.get("action")

        if action == "create":
            payload = item.get("create_payload") or {}
            if not isinstance(payload, dict):
                payload = payload.model_dump()

            local_id = item.get("local_incident_id") or payload.get("local_incident_id")

            result = create_incident_idempotent(
                payload,
                subject=subject,
                operation_id=operation_id,
                now=now,
            )

            if result["status"] == "applied" and local_id:
                local_to_server[local_id] = result["incident"]["id"]

            results.append(
                {
                    "queue_id": queue_id,
                    "operation_id": operation_id,
                    "replayed": result.get("replayed", False),
                    **result,
                }
            )

            if result["status"] == "applied":
                applied += 1
                if result.get("replayed"):
                    replayed += 1
            else:
                failed += 1

        elif action == "update":
            incident_id = item.get("incident_id")
            resolved_id = local_to_server.get(incident_id, incident_id)

            changes = item.get("changes") or {}
            if not isinstance(changes, dict):
                changes = changes.model_dump(exclude_unset=True, exclude_none=True)

            changes = {
                key: value
                for key, value in changes.items()
                if value is not None
                and key not in ("operation_id", "expected_version", "force")
            }

            result = update_incident_idempotent(
                resolved_id,
                changes,
                subject=subject,
                operation_id=operation_id,
                expected_version=item.get("expected_version"),
                force=item.get("force", False),
                now=now,
            )

            results.append(
                {
                    "queue_id": queue_id,
                    "operation_id": operation_id,
                    "incident_id": resolved_id,
                    "replayed": result.get("replayed", False),
                    **result,
                }
            )

            if result["status"] == "applied":
                applied += 1
                if result.get("replayed"):
                    replayed += 1
            elif result["status"] == "conflict":
                conflicts += 1
            else:
                failed += 1

        else:
            results.append(
                {
                    "queue_id": queue_id,
                    "operation_id": operation_id,
                    "status": "failed",
                    "incident": None,
                    "server_incident": None,
                    "conflicting_fields": None,
                    "error": f"Unknown sync action: {action}",
                    "replayed": False,
                }
            )
            failed += 1

    return {
        "results": results,
        "applied_count": applied,
        "conflict_count": conflicts,
        "failed_count": failed,
        "replayed_count": replayed,
        "server_time": now,
    }


def set_staffing(region: str, officers_on_duty: int) -> bool:
    if region not in REGIONS:
        return False

    if _is_postgres():
        with get_session() as session:
            record = session.get(StaffingRecord, region)
            if record is None:
                record = StaffingRecord(region=region, officers_on_duty=officers_on_duty)
                session.add(record)
            else:
                record.officers_on_duty = officers_on_duty
            session.commit()
    else:
        with _lock:
            _staffing[region] = officers_on_duty

    return True


def get_feed() -> dict[str, Any]:
    if _is_postgres():
        with get_session() as session:
            records = (
                session.execute(select(IncidentRecord).order_by(IncidentRecord.opened_at))
                .scalars()
                .all()
            )
            staffing_records = session.execute(select(StaffingRecord)).scalars().all()
            staffing_map = {
                record.region: record.officers_on_duty for record in staffing_records
            }
            incidents = [_normalize_incident_payload(record.payload) for record in records]

        return {
            "regions": list(REGIONS),
            "staffing": [
                {"region": region, "officers_on_duty": staffing_map.get(region, 0)}
                for region in REGIONS
            ],
            "incidents": incidents,
        }

    with _lock:
        enriched_incidents = []
        for incident in _incidents.values():
            item = _normalize_incident_payload(incident)
            if not item.get("voiceprint_match"):
                try:
                    from app.services import voice_fingerprint

                    v_match = voice_fingerprint.get_incident_voiceprint_alert(item["id"])
                    if v_match:
                        item["voiceprint_match"] = v_match
                except Exception:
                    pass
            enriched_incidents.append(item)

        return {
            "regions": list(REGIONS),
            "staffing": [
                {"region": region, "officers_on_duty": _staffing[region]}
                for region in REGIONS
            ],
            "incidents": enriched_incidents,
        }


def reset() -> None:
    """Clear incident and staffing data. Intended for tests."""
    global _incident_id_counter

    idempotency.reset()
    incident_event_bridge.reset_bridge_state()
    incident_event_bridge.sla_engine.reset()
    incident_event_bridge.crdt_sync_engine.reset()

    if _is_postgres():
        with get_session() as session:
            session.execute(delete(IncidentDomainEventRecord))
            session.execute(delete(IncidentRecord))
            session.execute(delete(StaffingRecord))
            session.execute(delete(SyncOperationRecord))
            session.execute(delete(IDCounter).where(IDCounter.name == "incident"))
            session.commit()
        return

    with _lock:
        _incidents.clear()
        _staffing.update({region: 0 for region in REGIONS})
        _incident_id_counter = itertools.count(1)


def save_triage_record(incident_id: str, triage: dict[str, Any]) -> bool:
    """Persist triage assessment and override history on the canonical incident."""
    if _is_postgres():
        with get_session() as session:
            record = session.execute(
                select(IncidentRecord)
                .where(IncidentRecord.id == incident_id)
                .with_for_update()
            ).scalar_one_or_none()
            if record is None:
                return False

            payload = _normalize_incident_payload(record.payload)
            payload["triage"] = dict(triage)
            record.payload = payload
            session.commit()
            return True

    with _lock:
        incident = _incidents.get(incident_id)
        if incident is None:
            return False
        incident["triage"] = dict(triage)
        return True


def update_incident_idempotent_authorized(
    principal,
    incident_id: str,
    changes: dict[str, Any],
    subject: str | None = None,
    operation_id: str | None = None,
    expected_version: int | None = None,
    force: bool = False,
    now: int | None = None,
) -> dict[str, Any]:
    """Authorize an incident update before applying its idempotent mutation."""
    from fastapi import HTTPException
    from app.security import has_permission, require_incident_scope

    if not has_permission(principal, "incidents", "update"):
        raise HTTPException(status_code=403, detail="Access forbidden")

    current = get_incident(incident_id)
    if current is None:
        return {
            "status": "failed",
            "incident": None,
            "server_incident": None,
            "conflicting_fields": None,
            "error": f"Incident {incident_id} not found on server",
            "replayed": False,
        }

    require_incident_scope(principal, current)
    if force and principal.role != "admin":
        raise HTTPException(status_code=403, detail="Forced version overrides are not permitted")

    return update_incident_idempotent(
        incident_id,
        changes,
        subject=subject or principal.subject,
        operation_id=operation_id,
        expected_version=expected_version,
        force=force,
        now=now,
    )