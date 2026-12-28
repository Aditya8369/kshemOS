"""Officer availability / duty status store (durable, shared database)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.schema import CreateTable

from app.services.persistence import (
    OfficerAvailabilityRecord,
    _cached_session_factory_for_url,
    database_url,
    get_session_factory,
    init_db,
    is_database_backend,
)

VALID_STATUSES = {"Available", "Busy", "Unavailable"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row_to_dict(row: OfficerAvailabilityRecord) -> dict[str, Any]:
    return {
        "officer_id": row.officer_id,
        "status": row.status,
        "updated_at": row.updated_at.isoformat(),
    }


@contextmanager
def _session():
    """Session backed by the configured DATABASE_URL (sqlite default: kshemos.db)."""
    if database_url() or is_database_backend():
        factory = get_session_factory()
    else:
        factory = _cached_session_factory_for_url("sqlite:///kshemos.db")
    with factory.begin() as session:
        if session.get_bind().dialect.name == "sqlite":
            session.execute(CreateTable(OfficerAvailabilityRecord.__table__, if_not_exists=True))
        yield session


def reset() -> None:
    with _session() as session:
        session.execute(delete(OfficerAvailabilityRecord))


def initialize_database() -> None:
    init_db()


def register_officer(officer_id: str, status: str = "Available") -> dict[str, Any]:
    officer_id = officer_id.strip() if officer_id else ""

    if not officer_id:
        raise ValueError("Officer ID is required")

    if status not in VALID_STATUSES:
        raise ValueError("Invalid availability status")

    now = _now()
    with _session() as session:
        session.execute(
            sqlite_insert(OfficerAvailabilityRecord)
            .values(officer_id=officer_id, status=status, updated_at=now)
            .on_conflict_do_update(
                index_elements=[OfficerAvailabilityRecord.officer_id],
                set_={"status": status, "updated_at": now},
            )
        )
    return get_availability(officer_id)


def get_availability(officer_id: str) -> Optional[dict[str, Any]]:
    with _session() as session:
        row = session.get(OfficerAvailabilityRecord, officer_id)
    return _row_to_dict(row) if row else None


def list_availability() -> list[dict[str, Any]]:
    with _session() as session:
        rows = session.execute(
            select(OfficerAvailabilityRecord).order_by(OfficerAvailabilityRecord.officer_id)
        ).scalars().all()
    return [_row_to_dict(row) for row in rows]


def update_availability(officer_id: str, status: str) -> Optional[dict[str, Any]]:
    if status not in VALID_STATUSES:
        raise ValueError("Invalid availability status")

    now = _now()
    with _session() as session:
        row = session.get(OfficerAvailabilityRecord, officer_id)
        if row is None:
            return None
        row.status = status
        row.updated_at = now
    return _row_to_dict(row)
