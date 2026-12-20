"""Database and in-memory persistence store for Cybercrime Victim Recovery Journeys."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.services.persistence import (
    RecoveryActionRecord,
    RecoveryJourneyRecord,
    RecoveryNoteRecord,
    get_session,
    init_db,
    is_database_backend,
)
from app.services.recovery_engine import (
    INCIDENT_CATEGORIES,
    RECOVERY_SAFETY_DISCLAIMER,
    VALID_ACTION_STATUSES,
    compute_journey_metrics,
    generate_recovery_actions,
)

_MEMORY_LOCK = Lock()
_MEMORY_JOURNEYS: dict[str, dict[str, Any]] = {}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.astimezone(timezone.utc).isoformat()


def _serialize_db_journey(row: RecoveryJourneyRecord) -> dict[str, Any]:
    actions = [
        {
            "id": act.id,
            "action_key": act.action_key,
            "title": act.title,
            "description": act.description,
            "priority": act.priority,
            "category": act.category,
            "steps": list(act.steps or []),
            "official_resource_label": act.official_resource_label,
            "official_resource_url": act.official_resource_url,
            "kshemos_view_key": act.kshemos_view_key,
            "kshemos_tool_label": act.kshemos_tool_label,
            "status": act.status,
            "sort_order": act.sort_order,
            "completed_at": _iso(act.completed_at),
        }
        for act in sorted(row.actions, key=lambda a: a.sort_order)
    ]
    notes = [
        {
            "id": note.id,
            "note_text": note.note_text,
            "follow_up_date": note.follow_up_date,
            "created_at": _iso(note.created_at),
        }
        for note in sorted(row.notes, key=lambda n: str(_iso(n.created_at) or ""), reverse=True)
    ]
    base = {
        "id": row.id,
        "incident_category": row.incident_category,
        "incident_category_label": INCIDENT_CATEGORIES.get(row.incident_category, {}).get(
            "label", row.incident_category
        ),
        "incident_date": row.incident_date,
        "financial_loss_occurred": row.financial_loss_occurred,
        "account_or_device_compromised": row.account_or_device_compromised,
        "official_complaint_submitted": row.official_complaint_submitted,
        "complaint_reference_number": row.complaint_reference_number,
        "follow_up_date": row.follow_up_date,
        "summary_note": row.summary_note,
        "status": row.status,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
        "safety_disclaimer": RECOVERY_SAFETY_DISCLAIMER,
        "actions": actions,
        "notes": notes,
    }
    metrics = compute_journey_metrics(base)
    return {**base, **metrics}


def _serialize_memory_journey(item: dict[str, Any]) -> dict[str, Any]:
    copy = deepcopy(item)
    copy.pop("user_subject", None)
    copy["safety_disclaimer"] = RECOVERY_SAFETY_DISCLAIMER
    copy["incident_category_label"] = INCIDENT_CATEGORIES.get(
        copy["incident_category"], {}
    ).get("label", copy["incident_category"])
    metrics = compute_journey_metrics(copy)
    return {**copy, **metrics}


def create_recovery_journey(
    user_subject: str,
    *,
    incident_category: str,
    incident_date: str | None = None,
    financial_loss_occurred: bool = False,
    account_or_device_compromised: bool = False,
    official_complaint_submitted: bool = False,
    complaint_reference_number: str | None = None,
    follow_up_date: str | None = None,
    summary_note: str | None = None,
) -> dict[str, Any]:
    """Create a recovery journey and persist generated recovery actions."""
    generated_actions = generate_recovery_actions(
        incident_category=incident_category,
        financial_loss_occurred=financial_loss_occurred,
        account_or_device_compromised=account_or_device_compromised,
        official_complaint_submitted=official_complaint_submitted,
    )
    journey_id = f"rcvy-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    if is_database_backend():
        init_db()
        with get_session() as session:
            journey = RecoveryJourneyRecord(
                id=journey_id,
                user_subject=user_subject,
                incident_category=incident_category,
                incident_date=incident_date,
                financial_loss_occurred=financial_loss_occurred,
                account_or_device_compromised=account_or_device_compromised,
                official_complaint_submitted=official_complaint_submitted,
                complaint_reference_number=complaint_reference_number,
                follow_up_date=follow_up_date,
                summary_note=summary_note,
                status="active",
                created_at=now,
                updated_at=now,
            )
            for act in generated_actions:
                journey.actions.append(
                    RecoveryActionRecord(
                        id=f"act-{uuid4().hex[:12]}",
                        action_key=act["action_key"],
                        title=act["title"],
                        description=act["description"],
                        priority=act["priority"],
                        category=act["category"],
                        steps=act["steps"],
                        official_resource_label=act["official_resource_label"],
                        official_resource_url=act["official_resource_url"],
                        kshemos_view_key=act["kshemos_view_key"],
                        kshemos_tool_label=act["kshemos_tool_label"],
                        status="pending",
                        sort_order=act["sort_order"],
                        completed_at=None,
                    )
                )
            session.add(journey)
            session.commit()
            loaded = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(RecoveryJourneyRecord.id == journey_id)
            )
            return _serialize_db_journey(loaded)

    actions_mem = [{**act, "id": f"act-{uuid4().hex[:12]}"} for act in generated_actions]
    record = {
        "id": journey_id,
        "user_subject": user_subject,
        "incident_category": incident_category,
        "incident_date": incident_date,
        "financial_loss_occurred": financial_loss_occurred,
        "account_or_device_compromised": account_or_device_compromised,
        "official_complaint_submitted": official_complaint_submitted,
        "complaint_reference_number": complaint_reference_number,
        "follow_up_date": follow_up_date,
        "summary_note": summary_note,
        "status": "active",
        "created_at": _iso(now),
        "updated_at": _iso(now),
        "actions": actions_mem,
        "notes": [],
    }
    with _MEMORY_LOCK:
        _MEMORY_JOURNEYS[journey_id] = record
    return _serialize_memory_journey(record)


def list_user_recovery_journeys(user_subject: str) -> list[dict[str, Any]]:
    """Return all recovery journeys owned by user_subject, newest first."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            rows = session.scalars(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(RecoveryJourneyRecord.user_subject == user_subject)
                .order_by(RecoveryJourneyRecord.created_at.desc())
            ).all()
            return [_serialize_db_journey(r) for r in rows]

    with _MEMORY_LOCK:
        owned = [
            _serialize_memory_journey(r)
            for r in _MEMORY_JOURNEYS.values()
            if r["user_subject"] == user_subject
        ]
    owned.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return owned


def get_user_recovery_journey(journey_id: str, user_subject: str) -> dict[str, Any] | None:
    """Return a single recovery journey only if owned by user_subject."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(
                    RecoveryJourneyRecord.id == journey_id,
                    RecoveryJourneyRecord.user_subject == user_subject,
                )
            )
            return _serialize_db_journey(row) if row is not None else None

    with _MEMORY_LOCK:
        item = _MEMORY_JOURNEYS.get(journey_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        return _serialize_memory_journey(item)


def update_recovery_action_status(
    journey_id: str,
    action_id: str,
    user_subject: str,
    new_status: str,
) -> dict[str, Any] | None:
    """Update an action's status and recalculate journey completion status."""
    if new_status not in VALID_ACTION_STATUSES:
        raise ValueError(f"Invalid action status '{new_status}'.")
    now = datetime.now(timezone.utc)

    if is_database_backend():
        init_db()
        with get_session() as session:
            journey = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(
                    RecoveryJourneyRecord.id == journey_id,
                    RecoveryJourneyRecord.user_subject == user_subject,
                )
            )
            if journey is None:
                return None
            target = next((a for a in journey.actions if a.id == action_id), None)
            if target is None:
                raise KeyError(action_id)
            target.status = new_status
            target.completed_at = now if new_status == "completed" else None
            journey.updated_at = now
            journey.status = (
                "completed"
                if journey.actions and all(a.status == "completed" for a in journey.actions)
                else "active"
            )
            session.commit()
            session.refresh(journey)
            return _serialize_db_journey(journey)

    with _MEMORY_LOCK:
        item = _MEMORY_JOURNEYS.get(journey_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        target = next((a for a in item["actions"] if a["id"] == action_id), None)
        if target is None:
            raise KeyError(action_id)
        target["status"] = new_status
        target["completed_at"] = _iso(now) if new_status == "completed" else None
        item["updated_at"] = _iso(now)
        item["status"] = (
            "completed"
            if item["actions"] and all(a["status"] == "completed" for a in item["actions"])
            else "active"
        )
        return _serialize_memory_journey(item)


def add_recovery_note(
    journey_id: str,
    user_subject: str,
    *,
    note_text: str,
    follow_up_date: str | None = None,
) -> dict[str, Any] | None:
    """Append a follow-up note to an owned recovery journey."""
    now = datetime.now(timezone.utc)
    note_id = f"note-{uuid4().hex[:12]}"

    if is_database_backend():
        init_db()
        with get_session() as session:
            journey = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(
                    RecoveryJourneyRecord.id == journey_id,
                    RecoveryJourneyRecord.user_subject == user_subject,
                )
            )
            if journey is None:
                return None
            note = RecoveryNoteRecord(
                id=note_id,
                journey_id=journey_id,
                note_text=note_text,
                follow_up_date=follow_up_date,
                created_at=now,
            )
            journey.notes.append(note)
            if follow_up_date is not None:
                journey.follow_up_date = follow_up_date
            journey.updated_at = now
            session.commit()
            loaded = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(RecoveryJourneyRecord.id == journey_id)
            )
            return _serialize_db_journey(loaded)

    with _MEMORY_LOCK:
        item = _MEMORY_JOURNEYS.get(journey_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        item["notes"].insert(
            0,
            {
                "id": note_id,
                "note_text": note_text,
                "follow_up_date": follow_up_date,
                "created_at": _iso(now),
            },
        )
        if follow_up_date is not None:
            item["follow_up_date"] = follow_up_date
        item["updated_at"] = _iso(now)
        return _serialize_memory_journey(item)


def update_recovery_journey_details(
    journey_id: str,
    user_subject: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    """Update supported metadata fields on an owned recovery journey."""
    now = datetime.now(timezone.utc)
    allowed_fields = {
        "official_complaint_submitted",
        "complaint_reference_number",
        "follow_up_date",
        "summary_note",
        "status",
    }

    if is_database_backend():
        init_db()
        with get_session() as session:
            journey = session.scalar(
                select(RecoveryJourneyRecord)
                .options(
                    selectinload(RecoveryJourneyRecord.actions),
                    selectinload(RecoveryJourneyRecord.notes),
                )
                .where(
                    RecoveryJourneyRecord.id == journey_id,
                    RecoveryJourneyRecord.user_subject == user_subject,
                )
            )
            if journey is None:
                return None
            for k, v in updates.items():
                if k in allowed_fields:
                    setattr(journey, k, v)
            journey.updated_at = now
            session.commit()
            session.refresh(journey)
            return _serialize_db_journey(journey)

    with _MEMORY_LOCK:
        item = _MEMORY_JOURNEYS.get(journey_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        for k, v in updates.items():
            if k in allowed_fields:
                item[k] = v
        item["updated_at"] = _iso(now)
        return _serialize_memory_journey(item)


def delete_user_recovery_journey(journey_id: str, user_subject: str) -> bool:
    """Delete a recovery journey only if owned by user_subject."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(RecoveryJourneyRecord).where(
                    RecoveryJourneyRecord.id == journey_id,
                    RecoveryJourneyRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    with _MEMORY_LOCK:
        item = _MEMORY_JOURNEYS.get(journey_id)
        if item is None or item["user_subject"] != user_subject:
            return False
        _MEMORY_JOURNEYS.pop(journey_id, None)
        return True


def clear_memory_recovery_journeys() -> None:
    """Clear in-memory recovery journey store (for tests)."""
    with _MEMORY_LOCK:
        _MEMORY_JOURNEYS.clear()
