"""Incident timeline annotations and bookmarks service (kept separate from immutable source events)."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

ALLOWED_CATEGORIES = {"observation", "hypothesis", "escalation", "evidence_link", "handoff"}
ALLOWED_VISIBILITY = {"private", "team", "tenant"}


@dataclass
class TimelineAnnotation:
    annotation_id: str
    tenant_id: str
    incident_id: str
    event_ref: Optional[str]
    timestamp_iso: str
    category: str
    visibility: str
    note: str
    bookmarked: bool
    creator: str
    created_at: str
    updated_at: str
    edit_history: list[dict[str, str]]


class TimelineAnnotationService:
    """Thread-safe annotation and bookmark store with tenant isolation and edit history."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._annotations: dict[str, TimelineAnnotation] = {}

    def create_annotation(
        self,
        *,
        tenant_id: str,
        incident_id: str,
        event_ref: Optional[str],
        timestamp_iso: str,
        category: str,
        visibility: str,
        note: str,
        bookmarked: bool,
        creator: str,
    ) -> dict[str, Any]:
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(f"Invalid category '{category}'")
        if visibility not in ALLOWED_VISIBILITY:
            raise ValueError(f"Invalid visibility '{visibility}'")
        clean_note = (note or "").strip()
        if not clean_note:
            raise ValueError("Annotation note cannot be empty")
        now = datetime.now(timezone.utc).isoformat()
        record = TimelineAnnotation(
            annotation_id=f"ANN-{uuid.uuid4().hex[:10].upper()}",
            tenant_id=tenant_id,
            incident_id=incident_id,
            event_ref=event_ref,
            timestamp_iso=timestamp_iso,
            category=category,
            visibility=visibility,
            note=clean_note,
            bookmarked=bool(bookmarked),
            creator=creator,
            created_at=now,
            updated_at=now,
            edit_history=[],
        )
        with self._lock:
            self._annotations[record.annotation_id] = record
            return asdict(record)

    def update_annotation(
        self,
        *,
        annotation_id: str,
        tenant_id: str,
        actor: str,
        note: Optional[str] = None,
        category: Optional[str] = None,
        bookmarked: Optional[bool] = None,
    ) -> dict[str, Any]:
        with self._lock:
            record = self._annotations.get(annotation_id)
            if not record or record.tenant_id != tenant_id:
                raise KeyError("Annotation not found")
            if record.creator != actor:
                raise PermissionError("Only the creator can edit this annotation")
            if category is not None:
                if category not in ALLOWED_CATEGORIES:
                    raise ValueError(f"Invalid category '{category}'")
                record.category = category
            if note is not None:
                clean_note = note.strip()
                if not clean_note:
                    raise ValueError("Annotation note cannot be empty")
                record.edit_history.append({
                    "previous_note": record.note,
                    "edited_by": actor,
                    "edited_at": datetime.now(timezone.utc).isoformat(),
                })
                record.note = clean_note
            if bookmarked is not None:
                record.bookmarked = bool(bookmarked)
            record.updated_at = datetime.now(timezone.utc).isoformat()
            return asdict(record)

    def delete_annotation(self, *, annotation_id: str, tenant_id: str, actor: str) -> dict[str, Any]:
        with self._lock:
            record = self._annotations.get(annotation_id)
            if not record or record.tenant_id != tenant_id:
                raise KeyError("Annotation not found")
            if record.creator != actor:
                raise PermissionError("Only the creator can delete this annotation")
            del self._annotations[annotation_id]
            return {"deleted": True, "annotation_id": annotation_id}

    def list_annotations(
        self,
        *,
        tenant_id: str,
        incident_id: str,
        viewer: str,
        category: Optional[str] = None,
        creator: Optional[str] = None,
        bookmarked_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        with self._lock:
            items = [
                a
                for a in self._annotations.values()
                if a.tenant_id == tenant_id
                and a.incident_id == incident_id
                and (a.visibility != "private" or a.creator == viewer)
                and (category is None or a.category == category)
                and (creator is None or a.creator == creator)
                and (not bookmarked_only or a.bookmarked)
            ]
            items.sort(key=lambda x: x.timestamp_iso)
            sliced = items[offset : offset + limit]
            return {"total": len(items), "offset": offset, "limit": limit, "annotations": [asdict(i) for i in sliced]}


timeline_annotation_service = TimelineAnnotationService()
