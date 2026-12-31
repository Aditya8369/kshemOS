"""Helpers for normalizing events in forensic investigation timelines."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def normalize_timeline_event(
    source: str,
    event: dict[str, Any],
    category: str,
) -> dict[str, Any]:
    """Convert a source event into a consistent, safe timeline representation."""
    original_timestamp = (
        event.get("timestamp")
        or event.get("created_at")
        or event.get("timestamp_ms")
    )

    timestamp_ms = None

    if isinstance(original_timestamp, (int, float)):
        timestamp_ms = int(
            original_timestamp
            if original_timestamp > 10_000_000_000
            else original_timestamp * 1000
        )
    elif isinstance(original_timestamp, str):
        try:
            parsed = datetime.fromisoformat(
                original_timestamp.replace("Z", "+00:00")
            )
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            timestamp_ms = int(parsed.timestamp() * 1000)
        except ValueError:
            timestamp_ms = None

    safe_metadata = {
        key: event[key]
        for key in ("status", "action", "severity", "filename", "evidence_id")
        if key in event
    }

    incident_id = (
        event.get("incident_id")
        or event.get("case_id")
        or event.get("resource_id")
    )

    return {
        "event_id": str(event.get("id") or event.get("event_id") or ""),
        "incident_id": incident_id,
        "request_id": event.get("request_id"),
        "category": category,
        "event_type": str(event.get("event_type") or event.get("action") or "event"),
        "title": str(event.get("title") or event.get("event_type") or category),
        "description": str(event.get("description") or ""),
        "source": source,
        "source_id": str(event.get("id") or event.get("event_id") or ""),
        "original_timestamp": original_timestamp,
        "timestamp_ms": timestamp_ms,
        "metadata": safe_metadata,
    }


def sort_timeline_events(
    events: list[dict[str, Any]],
    *,
    reverse: bool = False,
) -> list[dict[str, Any]]:
    """Sort timeline events in either direction, keeping unknown timestamps last."""
    return sorted(
        events,
        key=lambda event: (
            event.get("timestamp_ms") is None,
            -(event.get("timestamp_ms") or 0) if reverse
            else (event.get("timestamp_ms") or 0),
            event.get("event_id") or "",
        ),
    )
