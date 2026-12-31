"""Distress/silence scoring and deterministic priority queueing for voice safety hotline sessions.

Distinguishes observed silence/distress cues from confirmed emergencies: prolonged silence
alone never triggers a critical emergency classification without corroborating cues.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

PRIORITY_SLA_SECONDS = {
    "critical": 30,
    "high": 120,
    "routine": 300,
}

DISTRESS_PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    ("digital_arrest", re.compile(r"\b(digital arrest|cbi|narcotics|customs|warrant|video call)\b", re.I), 40),
    ("coercion_transfer", re.compile(r"\b(transfer now|safe account|escrow|keep secret|don't hang up|do not disconnect)\b", re.I), 35),
    ("distress_cue", re.compile(r"\b(help me|scared|threatening|freeze|locked|panicking|urgent)\b", re.I), 25),
]


def _parse_iso(raw: Any, fallback: datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return fallback
    return fallback


def score_and_prioritize_hotline_sessions(
    sessions: list[dict[str, Any]],
    *,
    max_queue_size: int = 200,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Score hotline sessions by distress/silence cues and return a prioritized queue."""
    if max_queue_size < 1 or max_queue_size > 1000:
        raise ValueError("max_queue_size must be between 1 and 1000.")

    ref_dt = reference_time or datetime.now(timezone.utc)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)

    scored: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    duplicates_ignored = 0

    for item in sessions or []:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("session_id") or "").strip()
        if not sid:
            continue
        if sid in seen_ids:
            duplicates_ignored += 1
            continue
        seen_ids.add(sid)

        transcript = str(item.get("transcript") or "")
        silence_seconds = max(0.0, float(item.get("silence_seconds", 0.0) or 0.0))
        queued_at = _parse_iso(item.get("queued_at"), ref_dt)
        wait_seconds = round(max(0.0, (ref_dt - queued_at).total_seconds()), 2)

        signals: list[str] = []
        score = 0
        has_distress_text = False
        for signal_id, pattern, weight in DISTRESS_PATTERNS:
            if pattern.search(transcript):
                score += weight
                signals.append(signal_id)
                has_distress_text = True

        # Prolonged silence contributes cautiously; alone it never exceeds routine/high threshold.
        if silence_seconds >= 20.0:
            score += 20 if has_distress_text else 15
            signals.append("prolonged_silence")
        elif silence_seconds >= 10.0:
            score += 10
            signals.append("extended_pause")

        priority_score = min(100, score)
        if priority_score >= 60 and has_distress_text:
            priority_tier = "critical"
        elif priority_score >= 30:
            priority_tier = "high"
        else:
            priority_tier = "routine"

        sla_seconds = PRIORITY_SLA_SECONDS[priority_tier]
        sla_breached = wait_seconds >= sla_seconds

        scored.append(
            {
                "session_id": sid,
                "priority_score": priority_score,
                "priority_tier": priority_tier,
                "signals": signals,
                "silence_seconds": silence_seconds,
                "queued_at": queued_at.isoformat(),
                "wait_seconds": wait_seconds,
                "sla_threshold_seconds": sla_seconds,
                "sla_breached": sla_breached,
                "requires_human_confirmation": has_distress_text or silence_seconds >= 20.0,
            }
        )

    scored.sort(key=lambda s: (-s["priority_score"], s["queued_at"], s["session_id"]))
    bounded = scored[:max_queue_size]
    overflow_count = max(0, len(scored) - len(bounded))

    return {
        "queue": bounded,
        "total_queued": len(bounded),
        "duplicates_ignored": duplicates_ignored,
        "overflow_count": overflow_count,
        "sla_breach_count": sum(1 for s in bounded if s["sla_breached"]),
        "critical_count": sum(1 for s in bounded if s["priority_tier"] == "critical"),
        "assessment_note": (
            "Priority scores reflect observed transcript/silence signals for triage ordering; "
            "prolonged silence alone is never classified as a confirmed emergency."
        ),
    }
