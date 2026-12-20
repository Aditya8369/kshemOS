"""Persistence store for Cyberbullying & Digital Extortion Response Center."""

from __future__ import annotations

import hashlib
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.services.custody_ledger import vault_ledger
from app.services.cyberbullying_service import CYBERBULLYING_CATEGORIES, validate_category
from app.services.persistence import (
    CyberbullyingCaseRecord,
    CyberbullyingEvidenceRecord,
    CyberbullyingIncidentRecord,
    get_session,
    init_db,
    is_database_backend,
)
from app.services.recovery_store import create_recovery_journey, get_user_recovery_journey

_MEMORY_LOCK = Lock()
_MEMORY_CASES: dict[str, dict[str, Any]] = {}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).isoformat()
    return dt.astimezone(timezone.utc).isoformat()


def _map_to_recovery_category(cb_category: str) -> str:
    if cb_category in {"social_media_impersonation", "fake_profile_harassment"}:
        return "social_media_compromise"
    return "other_cybercrime"


def _serialize_db_case(row: CyberbullyingCaseRecord, user_subject: str) -> dict[str, Any]:
    recovery_summary = None
    if row.recovery_journey_id:
        recovery_summary = get_user_recovery_journey(row.recovery_journey_id, user_subject)

    return {
        "id": row.id,
        "title": row.title,
        "category": row.category,
        "category_label": CYBERBULLYING_CATEGORIES.get(row.category, {}).get("label", row.category),
        "status": row.status,
        "recovery_journey_id": row.recovery_journey_id,
        "recovery_progress": (
            {
                "progress_percentage": recovery_summary["progress_percentage"],
                "completed_actions": recovery_summary["completed_actions"],
                "total_actions": recovery_summary["total_actions"],
            }
            if recovery_summary
            else None
        ),
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
        "incidents": [
            {
                "id": inc.id,
                "category": inc.category,
                "platform": inc.platform,
                "incident_date": inc.incident_date,
                "account_handle": inc.account_handle,
                "description": inc.description,
                "ai_classification": inc.ai_classification,
                "created_at": _iso(inc.created_at),
            }
            for inc in sorted(row.incidents, key=lambda i: (i.incident_date or "", str(_iso(i.created_at) or "")))
        ],
        "evidence_items": [
            {
                "id": ev.id,
                "incident_id": ev.incident_id,
                "vault_artifact_id": ev.vault_artifact_id,
                "sha256_hash": ev.sha256_hash,
                "evidence_type": ev.evidence_type,
                "filename": ev.filename,
                "mime_type": ev.mime_type,
                "size_bytes": ev.size_bytes,
                "source_url": ev.source_url,
                "notes": ev.notes,
                "created_at": _iso(ev.created_at),
            }
            for ev in sorted(row.evidence_items, key=lambda e: str(_iso(e.created_at) or ""), reverse=True)
        ],
    }


def _serialize_mem_case(item: dict[str, Any], user_subject: str) -> dict[str, Any]:
    copy = deepcopy(item)
    copy.pop("user_subject", None)
    copy["category_label"] = CYBERBULLYING_CATEGORIES.get(copy["category"], {}).get("label", copy["category"])
    recovery_summary = None
    if copy.get("recovery_journey_id"):
        recovery_summary = get_user_recovery_journey(copy["recovery_journey_id"], user_subject)
    copy["recovery_progress"] = (
        {
            "progress_percentage": recovery_summary["progress_percentage"],
            "completed_actions": recovery_summary["completed_actions"],
            "total_actions": recovery_summary["total_actions"],
        }
        if recovery_summary
        else None
    )
    copy["incidents"] = sorted(
        copy["incidents"],
        key=lambda i: (i.get("incident_date") or "", str(i.get("created_at") or "")),
    )
    return copy


def create_cyberbullying_case(
    user_subject: str,
    *,
    title: str,
    category: str,
    platform: str,
    description: str,
    incident_date: str | None = None,
    account_handle: str | None = None,
) -> dict[str, Any]:
    cat = validate_category(category)
    case_id = f"cbcase-{uuid4().hex[:12]}"
    inc_id = f"cbinc-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    recovery_journey = create_recovery_journey(
        user_subject,
        incident_category=_map_to_recovery_category(cat),
        incident_date=incident_date,
        account_or_device_compromised=(cat in {"social_media_impersonation", "fake_profile_harassment"}),
        summary_note=f"Linked to Cyberbullying Case: {title[:120]}",
    )
    recovery_id = recovery_journey["id"]

    if is_database_backend():
        init_db()
        with get_session() as session:
            case_row = CyberbullyingCaseRecord(
                id=case_id,
                user_subject=user_subject,
                title=title,
                category=cat,
                status="active",
                recovery_journey_id=recovery_id,
                created_at=now,
                updated_at=now,
            )
            case_row.incidents.append(
                CyberbullyingIncidentRecord(
                    id=inc_id,
                    category=cat,
                    platform=platform,
                    incident_date=incident_date,
                    account_handle=account_handle,
                    description=description,
                    created_at=now,
                )
            )
            session.add(case_row)
            session.commit()
            loaded = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(CyberbullyingCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded, user_subject)

    mem_case = {
        "id": case_id,
        "user_subject": user_subject,
        "title": title,
        "category": cat,
        "status": "active",
        "recovery_journey_id": recovery_id,
        "created_at": _iso(now),
        "updated_at": _iso(now),
        "incidents": [
            {
                "id": inc_id,
                "category": cat,
                "platform": platform,
                "incident_date": incident_date,
                "account_handle": account_handle,
                "description": description,
                "ai_classification": None,
                "created_at": _iso(now),
            }
        ],
        "evidence_items": [],
    }
    with _MEMORY_LOCK:
        _MEMORY_CASES[case_id] = mem_case
    return _serialize_mem_case(mem_case, user_subject)


def list_user_cases(user_subject: str) -> list[dict[str, Any]]:
    if is_database_backend():
        init_db()
        with get_session() as session:
            rows = session.scalars(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(CyberbullyingCaseRecord.user_subject == user_subject)
                .order_by(CyberbullyingCaseRecord.created_at.desc())
            ).all()
            return [_serialize_db_case(r, user_subject) for r in rows]

    with _MEMORY_LOCK:
        owned = [_serialize_mem_case(c, user_subject) for c in _MEMORY_CASES.values() if c["user_subject"] == user_subject]
    owned.sort(key=lambda c: str(c.get("created_at") or ""), reverse=True)
    return owned


def get_user_case(case_id: str, user_subject: str) -> dict[str, Any] | None:
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(
                    CyberbullyingCaseRecord.id == case_id,
                    CyberbullyingCaseRecord.user_subject == user_subject,
                )
            )
            return _serialize_db_case(row, user_subject) if row is not None else None

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        return _serialize_mem_case(item, user_subject)


def update_user_case(case_id: str, user_subject: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc)
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(
                    CyberbullyingCaseRecord.id == case_id,
                    CyberbullyingCaseRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return None
            if "title" in updates and updates["title"] is not None:
                row.title = updates["title"]
            if "status" in updates and updates["status"] is not None:
                row.status = updates["status"]
            row.updated_at = now
            session.commit()
            session.refresh(row)
            return _serialize_db_case(row, user_subject)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        if "title" in updates and updates["title"] is not None:
            item["title"] = updates["title"]
        if "status" in updates and updates["status"] is not None:
            item["status"] = updates["status"]
        item["updated_at"] = _iso(now)
        return _serialize_mem_case(item, user_subject)


def add_incident_to_case(
    case_id: str,
    user_subject: str,
    *,
    category: str,
    platform: str,
    description: str,
    incident_date: str | None = None,
    account_handle: str | None = None,
) -> dict[str, Any] | None:
    cat = validate_category(category)
    inc_id = f"cbinc-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(
                    CyberbullyingCaseRecord.id == case_id,
                    CyberbullyingCaseRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return None
            row.incidents.append(
                CyberbullyingIncidentRecord(
                    id=inc_id,
                    category=cat,
                    platform=platform,
                    incident_date=incident_date,
                    account_handle=account_handle,
                    description=description,
                    created_at=now,
                )
            )
            row.updated_at = now
            session.commit()
            loaded = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(CyberbullyingCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded, user_subject)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        item["incidents"].append(
            {
                "id": inc_id,
                "category": cat,
                "platform": platform,
                "incident_date": incident_date,
                "account_handle": account_handle,
                "description": description,
                "ai_classification": None,
                "created_at": _iso(now),
            }
        )
        item["updated_at"] = _iso(now)
        return _serialize_mem_case(item, user_subject)


def attach_evidence_to_case(
    case_id: str,
    user_subject: str,
    *,
    filename: str,
    content_bytes: bytes,
    mime_type: str,
    evidence_type: str,
    incident_id: str | None = None,
    source_url: str | None = None,
    notes: str | None = None,
) -> dict[str, Any] | None:
    """Register evidence in the existing Digital Evidence Vault and link metadata to the case."""
    ev_id = f"cbev-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    sha256_hash = hashlib.sha256(content_bytes).hexdigest()
    vault_res = vault_ledger.intake_artifact(
        filename=filename,
        content=content_bytes,
        actor=user_subject,
    )
    artifact_id = vault_res["artifact_id"]

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(
                    CyberbullyingCaseRecord.id == case_id,
                    CyberbullyingCaseRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return None
            row.evidence_items.append(
                CyberbullyingEvidenceRecord(
                    id=ev_id,
                    incident_id=incident_id,
                    vault_artifact_id=artifact_id,
                    sha256_hash=sha256_hash,
                    evidence_type=evidence_type,
                    filename=filename,
                    mime_type=mime_type,
                    size_bytes=len(content_bytes),
                    source_url=source_url,
                    notes=notes,
                    created_at=now,
                )
            )
            row.updated_at = now
            session.commit()
            loaded = session.scalar(
                select(CyberbullyingCaseRecord)
                .options(
                    selectinload(CyberbullyingCaseRecord.incidents),
                    selectinload(CyberbullyingCaseRecord.evidence_items),
                )
                .where(CyberbullyingCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded, user_subject)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if item is None or item["user_subject"] != user_subject:
            return None
        item["evidence_items"].insert(
            0,
            {
                "id": ev_id,
                "incident_id": incident_id,
                "vault_artifact_id": artifact_id,
                "sha256_hash": sha256_hash,
                "evidence_type": evidence_type,
                "filename": filename,
                "mime_type": mime_type,
                "size_bytes": len(content_bytes),
                "source_url": source_url,
                "notes": notes,
                "created_at": _iso(now),
            },
        )
        item["updated_at"] = _iso(now)
        return _serialize_mem_case(item, user_subject)


def delete_user_case(case_id: str, user_subject: str) -> bool:
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(CyberbullyingCaseRecord).where(
                    CyberbullyingCaseRecord.id == case_id,
                    CyberbullyingCaseRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if item is None or item["user_subject"] != user_subject:
            return False
        _MEMORY_CASES.pop(case_id, None)
        return True


def clear_memory_cyberbullying_cases() -> None:
    with _MEMORY_LOCK:
        _MEMORY_CASES.clear()
