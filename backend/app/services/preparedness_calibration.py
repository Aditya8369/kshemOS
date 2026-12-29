"""Calibrated citizen cyber preparedness scoring and prioritized remediation planner."""

from __future__ import annotations

from typing import Any

PREPAREDNESS_PILLARS: dict[str, dict[str, Any]] = {
    "mfa_readiness": {
        "weight": 30,
        "priority": "critical",
        "title": "Enable Multi-Factor Authentication (MFA)",
        "action": "Enable app-based or hardware MFA on primary email, banking, and UPI accounts.",
    },
    "sim_lock_status": {
        "weight": 25,
        "priority": "critical",
        "title": "Enable SIM Lock PIN",
        "action": "Set a carrier SIM PIN to reduce SIM-swap interception risk.",
    },
    "upi_banking_hygiene": {
        "weight": 25,
        "priority": "high",
        "title": "Harden UPI & Banking Controls",
        "action": "Set daily transaction limits, disable unused international cards, and never share UPI PIN.",
    },
    "device_permissions": {
        "weight": 20,
        "priority": "medium",
        "title": "Review Device & App Permissions",
        "action": "Revoke SMS/accessibility permissions from untrusted apps and remove remote-access tools.",
    },
}

_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2}


def evaluate_calibrated_preparedness(responses: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute calibrated 0-100 readiness/risk scores and a prioritized remediation plan."""
    data = responses if isinstance(responses, dict) else {}
    readiness_score = 0
    missing_fields: list[str] = []
    category_breakdown: dict[str, dict[str, Any]] = {}
    remediation_plan: list[dict[str, Any]] = []

    for pillar_key, meta in PREPAREDNESS_PILLARS.items():
        weight = int(meta["weight"])
        if pillar_key not in data or data[pillar_key] is None:
            missing_fields.append(pillar_key)
            enabled = False
        elif isinstance(data[pillar_key], bool):
            enabled = data[pillar_key]
        else:
            raise ValueError(f"Field '{pillar_key}' must be a boolean")

        earned = weight if enabled else 0
        readiness_score += earned
        category_breakdown[pillar_key] = {
            "enabled": enabled,
            "weight": weight,
            "earned_points": earned,
        }
        if not enabled:
            remediation_plan.append(
                {
                    "pillar": pillar_key,
                    "priority": meta["priority"],
                    "title": meta["title"],
                    "action": meta["action"],
                    "estimated_score_gain": weight,
                }
            )

    remediation_plan.sort(
        key=lambda item: (_PRIORITY_ORDER.get(item["priority"], 9), -item["estimated_score_gain"], item["pillar"])
    )
    risk_score = 100 - readiness_score
    if risk_score >= 70:
        risk_band = "critical"
    elif risk_score >= 45:
        risk_band = "high"
    elif risk_score >= 20:
        risk_band = "medium"
    else:
        risk_band = "low"

    return {
        "readiness_score": readiness_score,
        "risk_score": risk_score,
        "risk_band": risk_band,
        "missing_fields": missing_fields,
        "category_breakdown": category_breakdown,
        "remediation_plan": remediation_plan,
    }
