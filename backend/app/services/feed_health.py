"""Durable threat intelligence feed health monitor with circuit-breaker hysteresis & outage MTTR."""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.feed_health_models import (
    TIFeedOutageEpisodeRow,
    TIFeedProbeRow,
    TIFeedSourceRow,
)
from app.services.persistence import Base, get_session


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class FeedHealthService:
    """Persistent feed health tracker with hysteresis breaker states and outage episode MTTR."""

    def __init__(
        self,
        database_url: str | None = None,
        *,
        failure_threshold: int = 3,
        recovery_threshold: int = 2,
    ) -> None:
        self._lock = threading.RLock()
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_threshold = max(1, recovery_threshold)
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [TIFeedSourceRow.__table__, TIFeedProbeRow.__table__, TIFeedOutageEpisodeRow.__table__]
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

    def _compute_state(self, src: TIFeedSourceRow, ref_now: datetime) -> tuple[str, Optional[float]]:
        if not src.enabled:
            return "disabled", None
        if src.breaker_state == "OPEN" or src.consecutive_failures >= self.failure_threshold:
            return "failing", None
        if not src.last_success_at:
            return "stale", None
        last_ok = _ensure_utc(src.last_success_at)
        age_minutes = max(0.0, (ref_now - last_ok).total_seconds() / 60.0)
        if age_minutes > src.polling_interval_minutes * 2:
            return "stale", round(age_minutes, 2)
        if age_minutes > src.polling_interval_minutes:
            return "delayed", round(age_minutes, 2)
        return "healthy", round(age_minutes, 2)

    @staticmethod
    def _row_to_dict(src: TIFeedSourceRow, state: str, age_minutes: Optional[float]) -> dict[str, Any]:
        return {
            "source_id": src.source_id,
            "provider": src.provider,
            "feed_type": src.feed_type,
            "enabled": bool(src.enabled),
            "polling_interval_minutes": src.polling_interval_minutes,
            "breaker_state": src.breaker_state,
            "consecutive_failures": src.consecutive_failures,
            "consecutive_successes": src.consecutive_successes,
            "last_attempt_at": _ensure_utc(src.last_attempt_at).isoformat() if src.last_attempt_at else None,
            "last_success_at": _ensure_utc(src.last_success_at).isoformat() if src.last_success_at else None,
            "last_error_summary": src.last_error_summary,
            "counts": dict(src.counts or {}),
            "health_state": state,
            "freshness_age_minutes": age_minutes,
        }

    def register_source(
        self,
        *,
        source_id: str,
        provider: str,
        feed_type: str,
        enabled: bool = True,
        polling_interval_minutes: int = 60,
    ) -> dict[str, Any]:
        default_counts = {"new": 0, "updated": 0, "unchanged": 0, "rejected": 0, "duplicate": 0}
        with self._lock, self._open_session() as session:
            existing = session.get(TIFeedSourceRow, source_id)
            if existing is None:
                existing = TIFeedSourceRow(
                    source_id=source_id,
                    provider=provider,
                    feed_type=feed_type,
                    enabled=enabled,
                    polling_interval_minutes=max(1, polling_interval_minutes),
                    breaker_state="CLOSED",
                    consecutive_failures=0,
                    consecutive_successes=0,
                    counts=default_counts,
                )
                session.add(existing)
            else:
                existing.provider = provider
                existing.feed_type = feed_type
                existing.enabled = enabled
                existing.polling_interval_minutes = max(1, polling_interval_minutes)
            session.commit()
            state, age = self._compute_state(existing, datetime.now(timezone.utc))
            return self._row_to_dict(existing, state, age)

    def record_fetch_result(
        self,
        *,
        source_id: str,
        success: bool,
        counts: Optional[dict[str, int]] = None,
        error_summary: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> dict[str, Any]:
        ts = _ensure_utc(now or datetime.now(timezone.utc))
        with self._lock, self._open_session() as session:
            src = session.get(TIFeedSourceRow, source_id)
            if not src:
                raise KeyError(f"Feed source '{source_id}' not found")
            src.last_attempt_at = ts
            session.add(
                TIFeedProbeRow(
                    source_id=source_id,
                    success=success,
                    error_summary=(error_summary[:256] if (not success and error_summary) else None),
                    probed_at=ts,
                )
            )
            if success:
                src.last_success_at = ts
                src.last_error_summary = None
                src.consecutive_failures = 0
                src.consecutive_successes += 1
                if counts:
                    src.counts = dict(counts)
                # Anti-flap hysteresis: OPEN -> HALF_OPEN on first success; CLOSED only after recovery_threshold.
                if src.breaker_state == "OPEN":
                    if src.consecutive_successes >= self.recovery_threshold:
                        src.breaker_state = "CLOSED"
                    else:
                        src.breaker_state = "HALF_OPEN"
                elif src.breaker_state == "HALF_OPEN":
                    if src.consecutive_successes >= self.recovery_threshold:
                        src.breaker_state = "CLOSED"
                elif src.breaker_state == "DEGRADED":
                    src.breaker_state = "CLOSED"

                if src.breaker_state == "CLOSED":
                    open_ep = session.execute(
                        select(TIFeedOutageEpisodeRow).where(
                            and_(
                                TIFeedOutageEpisodeRow.source_id == source_id,
                                TIFeedOutageEpisodeRow.resolved_at.is_(None),
                            )
                        ).limit(1)
                    ).scalar_one_or_none()
                    if open_ep is not None:
                        open_ep.resolved_at = ts
                        open_ep.mttr_seconds = max(0.0, (ts - _ensure_utc(open_ep.opened_at)).total_seconds())
            else:
                src.consecutive_successes = 0
                src.consecutive_failures += 1
                src.last_error_summary = (error_summary or "Provider fetch failed")[:200]
                if src.consecutive_failures >= self.failure_threshold:
                    if src.breaker_state != "OPEN":
                        src.breaker_state = "OPEN"
                        open_ep = session.execute(
                            select(TIFeedOutageEpisodeRow).where(
                                and_(
                                    TIFeedOutageEpisodeRow.source_id == source_id,
                                    TIFeedOutageEpisodeRow.resolved_at.is_(None),
                                )
                            ).limit(1)
                        ).scalar_one_or_none()
                        if open_ep is None:
                            session.add(TIFeedOutageEpisodeRow(source_id=source_id, opened_at=ts))
                else:
                    src.breaker_state = "DEGRADED"
            session.commit()
            state, age = self._compute_state(src, ts)
            return self._row_to_dict(src, state, age)

    def get_source_health(self, *, source_id: str, now: Optional[datetime] = None) -> dict[str, Any]:
        ref_now = _ensure_utc(now or datetime.now(timezone.utc))
        with self._lock, self._open_session() as session:
            src = session.get(TIFeedSourceRow, source_id)
            if not src:
                raise KeyError(f"Feed source '{source_id}' not found")
            state, age_minutes = self._compute_state(src, ref_now)
            return self._row_to_dict(src, state, age_minutes)

    def list_health(
        self,
        *,
        health_state: Optional[str] = None,
        feed_type: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> list[dict[str, Any]]:
        ref_now = _ensure_utc(now or datetime.now(timezone.utc))
        with self._lock, self._open_session() as session:
            rows = session.execute(select(TIFeedSourceRow)).scalars().all()
            results = []
            for src in rows:
                state, age_minutes = self._compute_state(src, ref_now)
                if (health_state is None or state == health_state) and (feed_type is None or src.feed_type == feed_type):
                    results.append(self._row_to_dict(src, state, age_minutes))
            return results

    def list_outage_episodes(self, source_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(TIFeedOutageEpisodeRow)
                .where(TIFeedOutageEpisodeRow.source_id == source_id)
                .order_by(TIFeedOutageEpisodeRow.opened_at.asc())
            ).scalars().all()
            return [
                {
                    "source_id": r.source_id,
                    "opened_at": _ensure_utc(r.opened_at).isoformat(),
                    "resolved_at": _ensure_utc(r.resolved_at).isoformat() if r.resolved_at else None,
                    "mttr_seconds": r.mttr_seconds,
                }
                for r in rows
            ]


feed_health_service = FeedHealthService()
