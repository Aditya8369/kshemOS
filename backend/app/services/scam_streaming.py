"""Session-scoped sliding-window streaming transcript scorer for Digital Arrest scam detection."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from app.services.scam_detection import analyze_transcript

_RISK_TIER_ORDER = {
    "inconclusive": 0,
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


@dataclass
class StreamingSession:
    """Isolated per-session state for sliding-window transcript scoring."""

    session_id: str
    window_size: int = 50
    overlap: int = 10
    max_buffer_tokens: int = 2000
    caller_claims_to_be: str | None = None
    model_version: str | None = None
    context: dict[str, Any] | None = None
    tokens: list[str] = field(default_factory=list)
    processed_windows: int = 0
    cumulative_risk: int = 0
    risk_level: str = "low"
    flagged_phrases: list[str] = field(default_factory=list)
    seen_phrases: set[str] = field(default_factory=set)
    is_finalized: bool = False
    last_updated: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


class SlidingWindowScamScorer:
    """Manages bounded, session-isolated sliding-window transcript scoring."""

    def __init__(self, ttl_seconds: float = 1800.0, max_sessions: int = 1000) -> None:
        self.ttl_seconds = max(1.0, float(ttl_seconds))
        self.max_sessions = max(1, int(max_sessions))
        self._sessions: dict[str, StreamingSession] = {}
        self._registry_lock = threading.Lock()

    def _evict_expired_locked(self, now: float) -> None:
        expired = [
            sid for sid, sess in self._sessions.items()
            if (now - sess.last_updated) > self.ttl_seconds
        ]
        for sid in expired:
            del self._sessions[sid]

    def create_session(
        self,
        session_id: str,
        window_size: int = 50,
        overlap: int = 10,
        max_buffer_tokens: int = 2000,
        caller_claims_to_be: str | None = None,
        model_version: str | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not session_id or not session_id.strip():
            raise ValueError("session_id must be non-empty")
        if window_size < 1:
            raise ValueError("window_size must be >= 1")
        if overlap < 0 or overlap >= window_size:
            raise ValueError("overlap must satisfy 0 <= overlap < window_size")

        now = time.monotonic()
        with self._registry_lock:
            self._evict_expired_locked(now)
            if session_id in self._sessions:
                raise ValueError(f"Session already exists: {session_id}")
            if len(self._sessions) >= self.max_sessions:
                oldest_sid = min(self._sessions, key=lambda k: self._sessions[k].last_updated)
                del self._sessions[oldest_sid]
            sess = StreamingSession(
                session_id=session_id,
                window_size=window_size,
                overlap=overlap,
                max_buffer_tokens=max_buffer_tokens,
                caller_claims_to_be=caller_claims_to_be,
                model_version=model_version,
                context=context,
                last_updated=now,
            )
            self._sessions[session_id] = sess
            return self._snapshot(sess, incremental_risk=0, newly_flagged_phrases=[], escalated=False)

    def _get_session(self, session_id: str) -> StreamingSession:
        now = time.monotonic()
        with self._registry_lock:
            self._evict_expired_locked(now)
            sess = self._sessions.get(session_id)
            if sess is None:
                raise KeyError(f"Unknown or expired session: {session_id}")
            return sess

    def _score_window(self, sess: StreamingSession, window_tokens: list[str]) -> tuple[int, list[str], bool]:
        text = " ".join(window_tokens)
        result = analyze_transcript(
            transcript=text,
            caller_claims_to_be=sess.caller_claims_to_be,
            model_version=sess.model_version,
            context=sess.context,
        )
        sess.processed_windows += 1

        raw_phrases = result.get("matched_phrases") or result.get("scam_phrases") or []
        newly_flagged: list[str] = []
        for phrase in raw_phrases:
            norm = str(phrase).strip().lower()
            if norm and norm not in sess.seen_phrases:
                sess.seen_phrases.add(norm)
                sess.flagged_phrases.append(str(phrase).strip())
                newly_flagged.append(str(phrase).strip())

        window_score = int(round(float(result.get("risk_score", 0))))
        prev_risk = sess.cumulative_risk
        # Only allow risk to increase when new evidence is discovered or a higher-risk window is observed
        if newly_flagged or window_score > prev_risk:
            sess.cumulative_risk = min(100, max(prev_risk, window_score))
        incremental_risk = max(0, sess.cumulative_risk - prev_risk)

        new_level = str(result.get("risk_level", sess.risk_level)).lower()
        escalated = _RISK_TIER_ORDER.get(new_level, 0) > _RISK_TIER_ORDER.get(sess.risk_level, 0)
        if escalated:
            sess.risk_level = new_level

        return incremental_risk, newly_flagged, escalated

    def submit_chunk(
        self,
        session_id: str,
        chunk: str,
        finalize: bool = False,
    ) -> dict[str, Any]:
        sess = self._get_session(session_id)
        with sess.lock:
            if sess.is_finalized:
                raise RuntimeError(f"Session {session_id} is already finalized")

            sess.last_updated = time.monotonic()
            new_tokens = chunk.split() if chunk else []
            if new_tokens:
                sess.tokens.extend(new_tokens)
                if len(sess.tokens) > sess.max_buffer_tokens:
                    sess.tokens = sess.tokens[-sess.max_buffer_tokens:]

            total_incremental = 0
            all_newly_flagged: list[str] = []
            any_escalated = False

            step = sess.window_size - sess.overlap
            while len(sess.tokens) >= sess.window_size:
                window = sess.tokens[:sess.window_size]
                inc, newly, esc = self._score_window(sess, window)
                total_incremental += inc
                all_newly_flagged.extend(newly)
                any_escalated = any_escalated or esc
                sess.tokens = sess.tokens[step:]

            if finalize:
                if sess.tokens:
                    inc, newly, esc = self._score_window(sess, sess.tokens)
                    total_incremental += inc
                    all_newly_flagged.extend(newly)
                    any_escalated = any_escalated or esc
                sess.tokens.clear()
                sess.is_finalized = True

            return self._snapshot(
                sess,
                incremental_risk=total_incremental,
                newly_flagged_phrases=all_newly_flagged,
                escalated=any_escalated,
            )

    def finalize_session(self, session_id: str) -> dict[str, Any]:
        return self.submit_chunk(session_id, "", finalize=True)

    def get_status(self, session_id: str) -> dict[str, Any]:
        sess = self._get_session(session_id)
        with sess.lock:
            return self._snapshot(sess, incremental_risk=0, newly_flagged_phrases=[], escalated=False)

    def delete_session(self, session_id: str) -> None:
        with self._registry_lock:
            sess = self._sessions.pop(session_id, None)
        if sess is not None:
            with sess.lock:
                sess.tokens.clear()
                sess.seen_phrases.clear()
                sess.flagged_phrases.clear()

    @staticmethod
    def _snapshot(
        sess: StreamingSession,
        *,
        incremental_risk: int,
        newly_flagged_phrases: list[str],
        escalated: bool,
    ) -> dict[str, Any]:
        return {
            "session_id": sess.session_id,
            "risk_score": sess.cumulative_risk,
            "risk_level": sess.risk_level,
            "incremental_risk": incremental_risk,
            "cumulative_risk": sess.cumulative_risk,
            "flagged_phrases": list(sess.flagged_phrases),
            "newly_flagged_phrases": list(newly_flagged_phrases),
            "processed_windows": sess.processed_windows,
            "buffered_tokens": len(sess.tokens),
            "escalated": escalated,
            "is_finalized": sess.is_finalized,
        }


default_streaming_scorer = SlidingWindowScamScorer()
