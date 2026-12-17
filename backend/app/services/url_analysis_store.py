"""Persistence and user-scoped access control for URL analysis history."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select

from app.services.persistence import (
    UrlAnalysisRecord,
    get_session,
    init_db,
    is_database_backend,
)

_MEMORY_LOCK = Lock()
_MEMORY_ANALYSES: list[dict[str, Any]] = []


def _record_to_summary(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": record["id"],
        "normalized_url": record["normalized_url"],
        "domain": record["domain"],
        "risk_score": record["risk_score"],
        "risk_level": record["risk_level"],
        "created_at": record["created_at"],
    }


def _db_row_to_dict(row: UrlAnalysisRecord) -> dict[str, Any]:
    created_iso = (
        row.created_at.astimezone(timezone.utc).isoformat()
        if row.created_at.tzinfo is not None
        else row.created_at.replace(tzinfo=timezone.utc).isoformat()
    )
    payload = deepcopy(row.payload or {})
    return {
        "id": row.id,
        "user_subject": row.user_subject,
        "normalized_url": row.normalized_url,
        "domain": row.domain,
        "risk_score": row.risk_score,
        "risk_level": row.risk_level,
        "indicators": deepcopy(row.findings or []),
        "reputation_summary": deepcopy(row.reputation_summary or {}),
        "positive_findings": payload.get("positive_findings", []),
        "negative_findings": payload.get("negative_findings", []),
        "explanation": payload.get("explanation", ""),
        "safety_disclaimer": payload.get("safety_disclaimer", ""),
        "recommended_actions": payload.get("recommended_actions", []),
        "redirect_analysis": payload.get("redirect_analysis", {}),
        "protocol": payload.get("protocol", ""),
        "created_at": created_iso,
    }


def save_url_analysis(user_subject: str, analysis: dict[str, Any]) -> dict[str, Any]:
    """Persist a URL analysis for an authenticated user and return the saved record."""
    analysis_id = f"urlchk-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    created_iso = now.isoformat()

    payload_extras = {
        "protocol": analysis.get("protocol", ""),
        "positive_findings": analysis.get("positive_findings", []),
        "negative_findings": analysis.get("negative_findings", []),
        "explanation": analysis.get("explanation", ""),
        "safety_disclaimer": analysis.get("safety_disclaimer", ""),
        "recommended_actions": analysis.get("recommended_actions", []),
        "redirect_analysis": analysis.get("redirect_analysis", {}),
    }

    if is_database_backend():
        init_db()
        with get_session() as session:
            row = UrlAnalysisRecord(
                id=analysis_id,
                user_subject=user_subject,
                normalized_url=analysis["normalized_url"],
                domain=analysis["domain"],
                risk_score=int(analysis["risk_score"]),
                risk_level=analysis["risk_level"],
                findings=analysis.get("indicators", []),
                reputation_summary=analysis.get("reputation_summary", {}),
                payload=payload_extras,
                created_at=now,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return _db_row_to_dict(row)

    item = {
        "id": analysis_id,
        "user_subject": user_subject,
        "normalized_url": analysis["normalized_url"],
        "domain": analysis["domain"],
        "risk_score": int(analysis["risk_score"]),
        "risk_level": analysis["risk_level"],
        "indicators": deepcopy(analysis.get("indicators", [])),
        "reputation_summary": deepcopy(analysis.get("reputation_summary", {})),
        **deepcopy(payload_extras),
        "created_at": created_iso,
    }
    with _MEMORY_LOCK:
        _MEMORY_ANALYSES.insert(0, item)
    return deepcopy(item)


def list_user_url_analyses(
    user_subject: str,
    *,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """Return paginated URL analysis summaries owned by user_subject."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            total = int(
                session.scalar(
                    select(func.count())
                    .select_from(UrlAnalysisRecord)
                    .where(UrlAnalysisRecord.user_subject == user_subject)
                )
                or 0
            )
            rows = session.scalars(
                select(UrlAnalysisRecord)
                .where(UrlAnalysisRecord.user_subject == user_subject)
                .order_by(UrlAnalysisRecord.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).all()
            items = [_record_to_summary(_db_row_to_dict(r)) for r in rows]
            return {
                "items": items,
                "total": total,
                "limit": limit,
                "offset": offset,
            }

    with _MEMORY_LOCK:
        owned = [r for r in _MEMORY_ANALYSES if r["user_subject"] == user_subject]
        total = len(owned)
        page = owned[offset : offset + limit]
        return {
            "items": [_record_to_summary(r) for r in page],
            "total": total,
            "limit": limit,
            "offset": offset,
        }


def get_user_url_analysis(analysis_id: str, user_subject: str) -> dict[str, Any] | None:
    """Return a single full URL analysis only if owned by user_subject."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(UrlAnalysisRecord).where(
                    UrlAnalysisRecord.id == analysis_id,
                    UrlAnalysisRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return None
            return _db_row_to_dict(row)

    with _MEMORY_LOCK:
        for item in _MEMORY_ANALYSES:
            if item["id"] == analysis_id and item["user_subject"] == user_subject:
                return deepcopy(item)
    return None


def delete_user_url_analysis(analysis_id: str, user_subject: str) -> bool:
    """Delete a URL analysis only if owned by user_subject."""
    if is_database_backend():
        init_db()
        with get_session() as session:
            row = session.scalar(
                select(UrlAnalysisRecord).where(
                    UrlAnalysisRecord.id == analysis_id,
                    UrlAnalysisRecord.user_subject == user_subject,
                )
            )
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    with _MEMORY_LOCK:
        for idx, item in enumerate(_MEMORY_ANALYSES):
            if item["id"] == analysis_id and item["user_subject"] == user_subject:
                _MEMORY_ANALYSES.pop(idx)
                return True
    return False


def clear_memory_analyses() -> None:
    """Clear in-memory URL analysis store (for tests)."""
    with _MEMORY_LOCK:
        _MEMORY_ANALYSES.clear()
