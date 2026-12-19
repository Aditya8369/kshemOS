"""Persistence store for Cross-Platform Digital Identity Impersonation Tracker."""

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
from app.services.impersonation_service import (
    VALID_CASE_STATUSES,
    analyze_profile_similarity,
    identify_platform_from_url,
)
from app.services.persistence import (
    ImpersonationCaseRecord,
    ImpersonationEvidenceRecord,
    ImpersonationProfileRecord,
    get_session,
    init_db,
    is_database_backend,
)

_MEMORY_LOCK = Lock()
_MEMORY_CASES: dict[str, dict[str, Any]] = {}


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat() if dt.tzinfo is None else dt.astimezone(timezone.utc).isoformat()


def _serialize_db_case(row: ImpersonationCaseRecord) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "reference_display_name": row.reference_display_name,
        "reference_username": row.reference_username,
        "reference_bio": row.reference_bio,
        "status": row.status,
        "platform_report_reference": row.platform_report_reference,
        "notes": row.notes,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
        "profiles": [
            {
                "id": p.id,
                "platform": p.platform,
                "profile_url": p.profile_url,
                "username": p.username,
                "display_name": p.display_name,
                "bio": p.bio,
                "access_status": p.access_status,
                "similarity_result": p.similarity_result,
                "risk_score": p.risk_score,
                "risk_level": p.risk_level,
                "created_at": _iso(p.created_at),
            }
            for p in row.profiles
        ],
        "evidence_items": [
            {
                "id": e.id,
                "profile_id": e.profile_id,
                "vault_artifact_id": e.vault_artifact_id,
                "sha256_hash": e.sha256_hash,
                "evidence_type": e.evidence_type,
                "filename": e.filename,
                "mime_type": e.mime_type,
                "size_bytes": e.size_bytes,
                "source_url": e.source_url,
                "notes": e.notes,
                "created_at": _iso(e.created_at),
            }
            for e in row.evidence_items
        ],
    }


def _serialize_mem_case(item: dict[str, Any]) -> dict[str, Any]:
    copy = deepcopy(item)
    copy.pop("user_subject", None)
    return copy


def create_impersonation_case(
    user_subject: str,
    *,
    title: str,
    reference_display_name: str | None = None,
    reference_username: str | None = None,
    reference_bio: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    case_id = f"impcase-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = ImpersonationCaseRecord(
                id=case_id,
                user_subject=user_subject,
                title=title,
                reference_display_name=reference_display_name,
                reference_username=reference_username,
                reference_bio=reference_bio,
                status="new",
                notes=notes,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.commit()
            loaded = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded)

    item = {
        "id": case_id,
        "user_subject": user_subject,
        "title": title,
        "reference_display_name": reference_display_name,
        "reference_username": reference_username,
        "reference_bio": reference_bio,
        "status": "new",
        "platform_report_reference": None,
        "notes": notes,
        "created_at": _iso(now),
        "updated_at": _iso(now),
        "profiles": [],
        "evidence_items": [],
    }
    with _MEMORY_LOCK:
        _MEMORY_CASES[case_id] = item
    return _serialize_mem_case(item)


def list_impersonation_cases(user_subject: str) -> list[dict[str, Any]]:
    if is_database_backend():
        init_db()
        with get_session() as session:
            rows = session.scalars(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.user_subject == user_subject)
                .order_by(ImpersonationCaseRecord.created_at.desc())
            ).all()
            return [_serialize_db_case(r) for r in rows]

    with _MEMORY_LOCK:
        owned = [_serialize_mem_case(c) for c in _MEMORY_CASES.values() if c["user_subject"] == user_subject]
    owned.sort(key=lambda c: str(c.get("created_at") or ""), reverse=True)
    return owned


def get_impersonation_case(case_id: str, user_subject: str) -> dict[str, Any] | None:
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id, ImpersonationCaseRecord.user_subject == user_subject)
            )
            return _serialize_db_case(row) if row else None

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if not item or item["user_subject"] != user_subject:
            return None
        return _serialize_mem_case(item)


def update_impersonation_case(case_id: str, user_subject: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    if "status" in updates and updates["status"] not in VALID_CASE_STATUSES:
        raise ValueError(f"Unsupported case status '{updates['status']}'.")
    now = datetime.now(timezone.utc)
    allowed = {"title", "status", "platform_report_reference", "notes"}

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id, ImpersonationCaseRecord.user_subject == user_subject)
            )
            if not row:
                return None
            for k, v in updates.items():
                if k in allowed:
                    setattr(row, k, v)
            row.updated_at = now
            session.commit()
            session.refresh(row)
            return _serialize_db_case(row)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if not item or item["user_subject"] != user_subject:
            return None
        for k, v in updates.items():
            if k in allowed:
                item[k] = v
        item["updated_at"] = _iso(now)
        return _serialize_mem_case(item)


def add_profile_to_case(
    case_id: str,
    user_subject: str,
    *,
    profile_url: str,
    username: str | None = None,
    display_name: str | None = None,
    bio: str | None = None,
    access_status: str = "public",
) -> dict[str, Any] | None:
    parsed_plat = identify_platform_from_url(profile_url)
    final_username = (username or parsed_plat["extracted_handle"] or "").strip() or None
    now = datetime.now(timezone.utc)
    prof_id = f"impprof-{uuid4().hex[:12]}"

    case_obj = get_impersonation_case(case_id, user_subject)
    if not case_obj:
        return None

    sim = analyze_profile_similarity(
        reference_username=case_obj.get("reference_username") or "",
        reference_display_name=case_obj.get("reference_display_name") or "",
        reference_bio=case_obj.get("reference_bio") or "",
        suspect_username=final_username or "",
        suspect_display_name=display_name or "",
        suspect_bio=bio or "",
        profile_url=parsed_plat["normalized_url"],
    )

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id, ImpersonationCaseRecord.user_subject == user_subject)
            )
            if not row:
                return None
            row.profiles.append(
                ImpersonationProfileRecord(
                    id=prof_id,
                    platform=parsed_plat["platform"],
                    profile_url=parsed_plat["normalized_url"],
                    username=final_username,
                    display_name=display_name,
                    bio=bio,
                    access_status=access_status,
                    similarity_result=sim,
                    risk_score=sim["risk_score"],
                    risk_level=sim["risk_level"],
                    created_at=now,
                )
            )
            row.updated_at = now
            session.commit()
            loaded = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if not item or item["user_subject"] != user_subject:
            return None
        item["profiles"].append(
            {
                "id": prof_id,
                "platform": parsed_plat["platform"],
                "profile_url": parsed_plat["normalized_url"],
                "username": final_username,
                "display_name": display_name,
                "bio": bio,
                "access_status": access_status,
                "similarity_result": sim,
                "risk_score": sim["risk_score"],
                "risk_level": sim["risk_level"],
                "created_at": _iso(now),
            }
        )
        item["updated_at"] = _iso(now)
        return _serialize_mem_case(item)


def attach_impersonation_evidence(
    case_id: str,
    user_subject: str,
    *,
    filename: str,
    content_bytes: bytes,
    mime_type: str,
    evidence_type: str,
    profile_id: str | None = None,
    source_url: str | None = None,
    notes: str | None = None,
) -> dict[str, Any] | None:
    ev_id = f"impev-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    sha256_hash = hashlib.sha256(content_bytes).hexdigest()
    vault_res = vault_ledger.intake_artifact(filename=filename, content=content_bytes, actor=user_subject)

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id, ImpersonationCaseRecord.user_subject == user_subject)
            )
            if not row:
                return None
            row.evidence_items.append(
                ImpersonationEvidenceRecord(
                    id=ev_id,
                    profile_id=profile_id,
                    vault_artifact_id=vault_res["artifact_id"],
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
                select(ImpersonationCaseRecord)
                .options(selectinload(ImpersonationCaseRecord.profiles), selectinload(ImpersonationCaseRecord.evidence_items))
                .where(ImpersonationCaseRecord.id == case_id)
            )
            return _serialize_db_case(loaded)

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if not item or item["user_subject"] != user_subject:
            return None
        item["evidence_items"].insert(
            0,
            {
                "id": ev_id,
                "profile_id": profile_id,
                "vault_artifact_id": vault_res["artifact_id"],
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
        return _serialize_mem_case(item)


def delete_impersonation_case(case_id: str, user_subject: str) -> bool:
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(ImpersonationCaseRecord).where(
                    ImpersonationCaseRecord.id == case_id,
                    ImpersonationCaseRecord.user_subject == user_subject,
                )
            )
            if not row:
                return False
            session.delete(row)
            session.commit()
            return True

    with _MEMORY_LOCK:
        item = _MEMORY_CASES.get(case_id)
        if not item or item["user_subject"] != user_subject:
            return False
        _MEMORY_CASES.pop(case_id, None)
        return True


def clear_memory_impersonation_cases() -> None:
    with _MEMORY_LOCK:
        _MEMORY_CASES.clear()
