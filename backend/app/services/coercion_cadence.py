"""Cadence-aware psychological pressure & coercion analyzer for consecutive transcript turns."""

from __future__ import annotations

from typing import Any

_WEIGHTED_CUES: dict[str, tuple[str, int]] = {
    "do not disconnect": ("isolation", 18),
    "don't disconnect": ("isolation", 18),
    "do not tell anyone": ("isolation", 20),
    "don't tell family": ("isolation", 20),
    "lock your room": ("isolation", 22),
    "stay on video": ("isolation", 16),
    "within 15 minutes": ("deadline_pressure", 18),
    "within 30 minutes": ("deadline_pressure", 16),
    "immediately": ("urgency", 10),
    "right now": ("urgency", 10),
    "urgent": ("urgency", 8),
    "arrest warrant": ("authority_threat", 22),
    "digital arrest": ("authority_threat", 25),
    "transfer now": ("financial_urgency", 20),
    "safe account": ("financial_urgency", 22),
    "jail": ("authority_threat", 18),
}


def analyze_coercion_cadence(segments: list[str]) -> dict[str, Any]:
    """Analyze consecutive transcript segments for escalating urgency, isolation, and deadline pressure."""
    clean_segments = [str(s).strip() for s in (segments or []) if str(s).strip()]
    if not clean_segments:
        return {
            "coercion_index": 0,
            "escalation_slope": 0.0,
            "segment_count": 0,
            "timeline": [],
            "uncertainty_note": "No transcript segments provided.",
        }

    timeline: list[dict[str, Any]] = []
    cumulative = 0

    for idx, text in enumerate(clean_segments):
        lower = text.lower()
        triggers: list[dict[str, Any]] = []
        turn_points = 0
        for phrase, (category, weight) in _WEIGHTED_CUES.items():
            pos = lower.find(phrase)
            if pos != -1:
                turn_points += weight
                triggers.append(
                    {
                        "phrase": phrase,
                        "category": category,
                        "weight": weight,
                        "start": pos,
                        "end": pos + len(phrase),
                    }
                )
        triggers.sort(key=lambda t: (t["start"], t["phrase"]))
        cumulative = min(100, cumulative + turn_points)
        timeline.append(
            {
                "turn_index": idx,
                "turn_score": turn_points,
                "cumulative_coercion_index": cumulative,
                "triggers": triggers,
            }
        )

    slope = (
        round((timeline[-1]["cumulative_coercion_index"] - timeline[0]["cumulative_coercion_index"]) / max(1, len(timeline) - 1), 2)
        if len(timeline) > 1
        else float(timeline[0]["cumulative_coercion_index"])
    )

    return {
        "coercion_index": cumulative,
        "escalation_slope": slope,
        "segment_count": len(timeline),
        "timeline": timeline,
        "uncertainty_note": "Heuristic language-pressure indicator only; isolated phrases do not prove coercion.",
    }
