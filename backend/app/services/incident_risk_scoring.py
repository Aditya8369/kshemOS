"""Configurable, explainable incident risk scoring."""

from __future__ import annotations

import math
import time
from typing import Any

DEFAULT_THRESHOLDS = {
    "low": 25,
    "medium": 50,
    "high": 75,
    "critical": 90,
}

DEFAULT_WEIGHTS = {
    "default": {
        "financial_impact": 0.30,
        "exposure": 0.25,
        "recurrence": 0.20,
        "threat_confidence": 0.25,
    },
    "financial_fraud": {
        "financial_impact": 0.40,
        "exposure": 0.20,
        "recurrence": 0.15,
        "threat_confidence": 0.25,
    },
    "cyber_security": {
        "financial_impact": 0.15,
        "exposure": 0.35,
        "recurrence": 0.15,
        "threat_confidence": 0.35,
    },
    "scam_call": {
        "financial_impact": 0.25,
        "exposure": 0.25,
        "recurrence": 0.25,
        "threat_confidence": 0.25,
    },
}

CONFIG = {
    "thresholds": dict(DEFAULT_THRESHOLDS),
    "weights": {key: dict(value) for key, value in DEFAULT_WEIGHTS.items()},
}

FACTORS = (
    "financial_impact",
    "exposure",
    "recurrence",
    "threat_confidence",
)


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return max(0.0, min(100.0, number))


def severity_for_score(score: float, thresholds: dict | None = None) -> str:
    limits = thresholds or CONFIG["thresholds"]
    if score >= limits["critical"]:
        return "critical"
    if score >= limits["high"]:
        return "high"
    if score >= limits["medium"]:
        return "medium"
    return "low"


def score_incident(
    incident: dict[str, Any],
    factors: dict[str, Any] | None = None,
    *,
    now_ms: int | None = None,
    config: dict | None = None,
) -> dict[str, Any]:
    """Calculate a normalized, explainable risk score.

    Factor inputs are numeric values in the range 0-100.
    Missing factors are excluded and reported, never silently treated as zero.
    """

    config = config or CONFIG
    supplied = dict(factors or {})

    category = str(
        incident.get("category") or supplied.get("category") or "default"
    ).strip().lower()

    weights = config["weights"].get(
        category,
        config["weights"]["default"],
    )

    available = {
        name: _number(supplied.get(name, incident.get(name)))
        for name in FACTORS
    }

    present = {
        name: value
        for name, value in available.items()
        if value is not None
    }

    missing = [name for name in FACTORS if name not in present]

    if present:
        total_weight = sum(weights[name] for name in present)
        raw_score = sum(
            present[name] * weights[name] for name in present
        ) / total_weight
    else:
        raw_score = 0.0

    score = round(raw_score, 2)

    # Incomplete evidence must never independently produce a critical rating.
    if missing:
        score = min(score, config["thresholds"]["high"] - 0.01)

    now = now_ms if now_ms is not None else int(time.time() * 1000)
    opened_at = incident.get("opened_at")
    try:
        opened_at = float(opened_at) if opened_at is not None else None
        if opened_at is not None and not math.isfinite(opened_at):
            opened_at = None
    except (TypeError, ValueError):
        opened_at = None

    age_hours = (
        max(0.0, (now - opened_at) / 3_600_000)
        if opened_at is not None
        else None
    )

    resolved = incident.get("status") == "resolved"

    # Aging affects queue priority, not the underlying threat score.
    age_priority = min(20.0, (age_hours or 0.0) / 6.0)
    if resolved:
        age_priority = 0.0

    priority_score = round(min(100.0, score + age_priority), 2)

    explanations = [
        f"{name.replace('_', ' ').title()}: {value:g}/100 "
        f"(weight {weights[name]:.0%})"
        for name, value in present.items()
    ]

    if missing:
        explanations.append(
            "Incomplete assessment: missing " + ", ".join(missing)
        )

    if age_hours is not None:
        explanations.append(
            f"Incident age: {age_hours:.1f} hours"
        )

    if resolved:
        explanations.append("Resolved incident: no active queue aging adjustment")

    severity = severity_for_score(score, config["thresholds"])

    return {
        "risk_score": score,
        "priority_score": priority_score,
        "calculated_severity": severity,
        "priority_rank": {
            "critical": 4,
            "high": 3,
            "medium": 2,
            "low": 1,
        }[severity],
        "category": category,
        "factors": {
            name: available[name] for name in FACTORS
        },
        "missing_factors": missing,
        "data_complete": not missing,
        "age_hours": round(age_hours, 2) if age_hours is not None else None,
        "is_resolved": resolved,
        "rationale": explanations,
        "weights": dict(weights),
    }


def update_config(
    *,
    thresholds: dict | None = None,
    weights: dict | None = None,
) -> dict:
    """Validate and update runtime scoring configuration."""

    if thresholds is not None:
        required = ("low", "medium", "high", "critical")
        values = {key: _number(thresholds.get(key)) for key in required}

        if any(value is None for value in values.values()):
            raise ValueError("All four thresholds must be finite numbers")

        if not (
            0 <= values["low"] < values["medium"]
            < values["high"] < values["critical"] <= 100
        ):
            raise ValueError("Thresholds must increase from 0 to 100")

        CONFIG["thresholds"] = values

    if weights is not None:
        for category, category_weights in weights.items():
            if not isinstance(category_weights, dict):
                raise ValueError("Each category must contain factor weights")

            if set(category_weights) != set(FACTORS):
                raise ValueError("Every category must define all four factors")

            parsed = {
                name: _number(value)
                for name, value in category_weights.items()
            }

            if any(value is None for value in parsed.values()):
                raise ValueError("Weights must be finite non-negative numbers")

            if sum(parsed.values()) <= 0:
                raise ValueError("Category weights must have a positive total")

            total = sum(parsed.values())
            CONFIG["weights"][category.lower()] = {
                name: value / total for name, value in parsed.items()
            }

    return {
        "thresholds": dict(CONFIG["thresholds"]),
        "weights": {
            key: dict(value) for key, value in CONFIG["weights"].items()
        },
    }
