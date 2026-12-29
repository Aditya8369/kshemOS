"""Deterministic turn-by-turn scam simulation replay & risk attribution engine."""

from __future__ import annotations

from typing import Any

from app.data.simulator_scenarios import SIMULATOR_SCENARIOS
from app.services.scam_detection import analyze_transcript


def _extract_detection_fields(raw: Any) -> tuple[int, str, list[str]]:
    if isinstance(raw, dict):
        return (
            int(raw.get("risk_score", 0)),
            str(raw.get("risk_band", "low")),
            sorted({str(p) for p in raw.get("matched_patterns", [])}),
        )
    return (
        int(getattr(raw, "risk_score", 0)),
        str(getattr(raw, "risk_band", "low")),
        sorted({str(p) for p in getattr(raw, "matched_patterns", [])}),
    )


def _extract_scenario_turns(scenario: dict[str, Any]) -> list[dict[str, str]]:
    """Extract ordered, cycle-safe dialogue turns from a scenario without mutating it."""
    nodes = scenario.get("nodes") or {}
    start_id = scenario.get("start_node_id")
    if not nodes or not start_id or start_id not in nodes:
        return []

    turns: list[dict[str, str]] = []
    visited: set[str] = set()
    current_id: str | None = str(start_id)

    while current_id and current_id not in visited and current_id in nodes:
        visited.add(current_id)
        node = nodes[current_id]
        prompt = str(node.get("scammer_prompt") or "").strip()
        if prompt:
            turns.append(
                {
                    "node_id": current_id,
                    "stage": str(node.get("stage") or current_id),
                    "text": prompt,
                }
            )
        # Follow the highest-risk-delta branch deterministically for worst-case replay
        choices = list(node.get("choices") or [])
        next_candidates = [
            c for c in choices if c.get("next_node_id") and c["next_node_id"] not in visited
        ]
        if not next_candidates:
            break
        best = max(next_candidates, key=lambda c: (int(c.get("risk_delta", 0)), str(c.get("choice_id", ""))))
        current_id = str(best["next_node_id"])

    return turns


def replay_scenario_turns(
    scenario_id: str,
    *,
    intervention_threshold: int = 60,
    custom_turns: list[str] | None = None,
) -> dict[str, Any]:
    """Replay dialogue turns sequentially and attribute risk score deltas per turn."""
    if not (1 <= intervention_threshold <= 100):
        raise ValueError("intervention_threshold must be between 1 and 100")

    if custom_turns is not None:
        turn_items = [
            {"node_id": f"turn_{i}", "stage": f"Turn {i + 1}", "text": str(t).strip()}
            for i, t in enumerate(custom_turns)
            if str(t).strip()
        ]
        clean_id = (scenario_id or "custom").strip()
    else:
        clean_id = (scenario_id or "").strip()
        scenario = SIMULATOR_SCENARIOS.get(clean_id)
        if not scenario:
            raise KeyError(f"Unknown simulator scenario '{clean_id}'")
        turn_items = _extract_scenario_turns(scenario)

    timeline: list[dict[str, Any]] = []
    cumulative_parts: list[str] = []
    seen_patterns: set[str] = set()
    prev_score = 0
    intervention_turn_index: int | None = None

    for idx, turn in enumerate(turn_items):
        cumulative_parts.append(turn["text"])
        cumulative_text = " ".join(cumulative_parts)
        score, band, patterns = _extract_detection_fields(analyze_transcript(cumulative_text))

        delta = score - prev_score
        newly_triggered = sorted(set(patterns) - seen_patterns)
        seen_patterns.update(patterns)

        crossed_now = intervention_turn_index is None and score >= intervention_threshold
        if crossed_now:
            intervention_turn_index = idx

        timeline.append(
            {
                "turn_index": idx,
                "node_id": turn["node_id"],
                "stage": turn["stage"],
                "text": turn["text"],
                "risk_score": score,
                "risk_delta": delta,
                "risk_band": band,
                "newly_triggered_patterns": newly_triggered,
                "cumulative_patterns": patterns,
                "intervention_triggered": crossed_now,
            }
        )
        prev_score = score

    return {
        "scenario_id": clean_id,
        "intervention_threshold": intervention_threshold,
        "total_turns": len(timeline),
        "final_risk_score": prev_score,
        "intervention_turn_index": intervention_turn_index,
        "timeline": timeline,
    }
