"""Threat intelligence feed freshness and source health monitoring service."""
from __future__ import annotations

import threading
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass
class FeedSource:
    source_id: str
    provider: str
    feed_type: str
    enabled: bool
    polling_interval_minutes: int
    last_attempt_at: Optional[str] = None
    last_success_at: Optional[str] = None
    consecutive_failures: int = 0
    last_error_summary: Optional[str] = None
    counts: dict[str, int] | None = None


class FeedHealthService:
    """Tracks per-source freshness, isolated ingestion counts, and bounded error summaries."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sources: dict[str, FeedSource] = {}

    def register_source(
        self,
        *,
        source_id: str,
        provider: str,
        feed_type: str,
        enabled: bool = True,
        polling_interval_minutes: int = 60,
    ) -> dict[str, Any]:
        src = FeedSource(
            source_id=source_id,
            provider=provider,
            feed_type=feed_type,
            enabled=enabled,
            polling_interval_minutes=max(1, polling_interval_minutes),
            counts={"new": 0, "updated": 0, "unchanged": 0, "rejected": 0, "duplicate": 0},
        )
        with self._lock:
            self._sources[source_id] = src
            return asdict(src)

    def record_fetch_result(
        self,
        *,
        source_id: str,
        success: bool,
        counts: Optional[dict[str, int]] = None,
        error_summary: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> dict[str, Any]:
        ts = (now or datetime.now(timezone.utc)).isoformat()
        with self._lock:
            src = self._sources.get(source_id)
            if not src:
                raise KeyError(f"Feed source '{source_id}' not found")
            src.last_attempt_at = ts
            if success:
                src.last_success_at = ts
                src.consecutive_failures = 0
                src.last_error_summary = None
                if counts:
                    src.counts = dict(counts)
            else:
                src.consecutive_failures += 1
                src.last_error_summary = (error_summary or "Provider fetch failed")[:200]
            return self.get_source_health(source_id=source_id, now=now)

    def _compute_state(self, src: FeedSource, ref_now: datetime) -> tuple[str, Optional[float]]:
        if not src.enabled:
            return "disabled", None
        if src.consecutive_failures >= 3:
            return "failing", None
        if not src.last_success_at:
            return "stale", None
        last_ok = datetime.fromisoformat(src.last_success_at.replace("Z", "+00:00"))
        age_minutes = max(0.0, (ref_now - last_ok).total_seconds() / 60.0)
        if age_minutes > src.polling_interval_minutes * 2:
            return "stale", round(age_minutes, 2)
        if age_minutes > src.polling_interval_minutes:
            return "delayed", round(age_minutes, 2)
        return "healthy", round(age_minutes, 2)

    def get_source_health(self, *, source_id: str, now: Optional[datetime] = None) -> dict[str, Any]:
        ref_now = now or datetime.now(timezone.utc)
        with self._lock:
            src = self._sources.get(source_id)
            if not src:
                raise KeyError(f"Feed source '{source_id}' not found")
            state, age_minutes = self._compute_state(src, ref_now)
            data = asdict(src)
            data["health_state"] = state
            data["freshness_age_minutes"] = age_minutes
            return data

    def list_health(
        self,
        *,
        health_state: Optional[str] = None,
        feed_type: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            results = [self.get_source_health(source_id=sid, now=now) for sid in self._sources]
            return [
                r
                for r in results
                if (health_state is None or r["health_state"] == health_state)
                and (feed_type is None or r["feed_type"] == feed_type)
            ]


feed_health_service = FeedHealthService()
