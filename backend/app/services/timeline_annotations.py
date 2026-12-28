"""Persistent incident timeline annotations with immutable revisions, OCC & soft-delete tombstones."""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session
from app.services.timeline_annotations_models import (
    TimelineAnnotationRevisionRow,
    TimelineAnnotationRow,
)

ALLOWED_CATEGORIES = {"observation", "hypothesis", "escalation", "evidence_link", "handoff"}
ALLOWED_VISIBILITY = {"private", "team", "tenant"}


class AnnotationConflictError(ValueError):
    """Raised when an annotation update supplies a stale expected_version."""


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class TimelineAnnotationService:
    """Durable annotation and bookmark store with versioned edit history and soft-delete tombstones."""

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
        tables = [TimelineAnnotationRow.__table__, TimelineAnnotationRevisionRow.__table__]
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

    @staticmethod
    def _serialize(session, row: TimelineAnnotationRow) -> dict[str, Any]:
        revs = session.execute(
            select(TimelineAnnotationRevisionRow)
            .where(TimelineAnnotationRevisionRow.annotation_id == row.annotation_id)
            .order_by(TimelineAnnotationRevisionRow.revision_num.asc())
        ).scalars().all()
        return {
            "annotation_id": row.annotation_id,
            "tenant_id": row.tenant_id,
            "incident_id": row.incident_id,
            "event_ref": row.event_ref,
            "timestamp_iso": row.timestamp_iso,
            "category": row.category,
            "visibility": row.visibility,
            "note": row.note,
            "bookmarked": bool(row.bookmarked),
            "creator": row.creator,
            "version": row.version,
            "deleted": bool(row.deleted),
            "deleted_by": row.deleted_by,
            "deleted_at": _ensure_utc(row.deleted_at).isoformat() if row.deleted_at else None,
            "created_at": _ensure_utc(row.created_at).isoformat(),
            "updated_at": _ensure_utc(row.updated_at).isoformat(),
            "edit_history": [
                {
                    "revision_num": r.revision_num,
                    "previous_note": r.previous_note,
                    "edited_by": r.edited_by,
                    "edited_at": _ensure_utc(r.edited_at).isoformat(),
                }
                for r in revs
            ],
        }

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
        now = datetime.now(timezone.utc)
        row = TimelineAnnotationRow(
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
            version=1,
            deleted=False,
            created_at=now,
            updated_at=now,
        )
        with self._lock, self._open_session() as session:
            session.add(row)
            session.commit()
            return self._serialize(session, row)

    def update_annotation(
        self,
        *,
        annotation_id: str,
        tenant_id: str,
        actor: str,
        note: Optional[str] = None,
        category: Optional[str] = None,
        bookmarked: Optional[bool] = None,
        expected_version: Optional[int] = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(TimelineAnnotationRow, annotation_id)
            if not row or row.tenant_id != tenant_id or row.deleted:
                raise KeyError("Annotation not found")
            if row.creator != actor:
                raise PermissionError("Only the creator can edit this annotation")
            if expected_version is not None and row.version != expected_version:
                raise AnnotationConflictError(
                    f"Version conflict: expected {expected_version}, actual {row.version}"
                )
            if category is not None:
                if category not in ALLOWED_CATEGORIES:
                    raise ValueError(f"Invalid category '{category}'")
                row.category = category
            if note is not None:
                clean_note = note.strip()
                if not clean_note:
                    raise ValueError("Annotation note cannot be empty")
                session.add(
                    TimelineAnnotationRevisionRow(
                        annotation_id=row.annotation_id,
                        revision_num=row.version,
                        previous_note=row.note,
                        edited_by=actor,
                        edited_at=now,
                    )
                )
                row.note = clean_note
            if bookmarked is not None:
                row.bookmarked = bool(bookmarked)
            row.version += 1
            row.updated_at = now
            session.commit()
            return self._serialize(session, row)

    def delete_annotation(self, *, annotation_id: str, tenant_id: str, actor: str) -> dict[str, Any]:
        """Soft-delete preserving immutable edit revisions as an audit tombstone."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(TimelineAnnotationRow, annotation_id)
            if not row or row.tenant_id != tenant_id or row.deleted:
                raise KeyError("Annotation not found")
            if row.creator != actor:
                raise PermissionError("Only the creator can delete this annotation")
            row.deleted = True
            row.deleted_by = actor
            row.deleted_at = now
            row.version += 1
            row.updated_at = now
            session.commit()
            return {"deleted": True, "annotation_id": annotation_id, "deleted_at": now.isoformat()}

    def list_annotations(
        self,
        *,
        tenant_id: str,
        incident_id: str,
        viewer: str,
        category: Optional[str] = None,
        creator: Optional[str] = None,
        bookmarked_only: bool = False,
        include_deleted: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            conds = [
                TimelineAnnotationRow.tenant_id == tenant_id,
                TimelineAnnotationRow.incident_id == incident_id,
            ]
            if not include_deleted:
                conds.append(TimelineAnnotationRow.deleted.is_(False))
            rows = session.execute(
                select(TimelineAnnotationRow).where(and_(*conds))
            ).scalars().all()

            items: list[dict[str, Any]] = []
            for r in rows:
                if r.visibility == "private" and r.creator != viewer:
                    continue
                if category and r.category != category:
                    continue
                if creator and r.creator != creator:
                    continue
                if bookmarked_only and not r.bookmarked:
                    continue
                items.append(self._serialize(session, r))

            items.sort(key=lambda x: (x["timestamp_iso"], x["created_at"]))
            total = len(items)
            return {
                "incident_id": incident_id,
                "total": total,
                "offset": offset,
                "limit": limit,
                "annotations": items[offset : offset + limit],
            }


timeline_annotation_service = TimelineAnnotationService()
