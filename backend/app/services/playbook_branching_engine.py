"""Conditional branching engine and step-level execution audit for incident playbooks.

Selects required SOP steps deterministically from incident attributes (severity,
financial loss, jurisdiction) and records immutable per-step audit entries.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

HIGH_LOSS_FREEZE_THRESHOLD_INR = 50000.0
MAX_PLAYBOOK_STEPS = 50

DEFAULT_BRANCH_RULES: list[dict[str, Any]] = [
    {
        "step_id": "intake_triage",
        "title": "Verify complaint details and classify incident typology",
        "mandatory": True,
        "condition": {},
    },
    {
        "step_id": "evidence_preservation",
        "title": "Preserve call logs, URLs, transaction receipts, and screenshots",
        "mandatory": True,
        "condition": {},
    },
    {
        "step_id": "bank_nodal_freeze_notice",
        "title": "Issue immediate lien / freeze notice to bank nodal officer",
        "mandatory": True,
        "condition": {"min_loss_inr": HIGH_LOSS_FREEZE_THRESHOLD_INR},
    },
    {
        "step_id": "ncrp_1930_escalation",
        "title": "File priority NCRP / 1930 escalation ticket",
        "mandatory": True,
        "condition": {"severities": ["high", "critical"]},
    },
    {
        "step_id": "interstate_nodal_coordination",
        "title": "Route mutual-aid coordination notice to receiving state cyber cell",
        "mandatory": True,
        "condition": {"require_cross_jurisdiction": True},
    },
    {
        "step_id": "citizen_advisory_closure",
        "title": "Share preventive security checklist and case reference with complainant",
        "mandatory": True,
        "condition": {},
    },
]


def _matches_condition(condition: dict[str, Any], incident: dict[str, Any]) -> tuple[bool, str]:
    if not condition:
        return True, "always_required"

    loss = float(incident.get("loss_inr", 0.0) or 0.0)
    severity = str(incident.get("severity") or "").strip().lower()
    jurisdiction = str(incident.get("jurisdiction") or "").strip().lower()
    origin_jurisdiction = str(incident.get("origin_jurisdiction") or jurisdiction).strip().lower()

    if "min_loss_inr" in condition:
        threshold = float(condition["min_loss_inr"])
        if loss < threshold:
            return False, f"loss_below_{threshold}"

    if "severities" in condition:
        allowed = {str(s).strip().lower() for s in condition["severities"]}
        if severity not in allowed:
            return False, f"severity_not_in_{sorted(allowed)}"

    if "jurisdictions" in condition:
        allowed_j = {str(j).strip().lower() for j in condition["jurisdictions"]}
        if jurisdiction not in allowed_j:
            return False, f"jurisdiction_not_in_{sorted(allowed_j)}"

    if condition.get("require_cross_jurisdiction"):
        if not jurisdiction or not origin_jurisdiction or jurisdiction == origin_jurisdiction:
            return False, "same_jurisdiction"

    return True, "condition_matched"


def evaluate_playbook_branches(
    incident: dict[str, Any],
    *,
    rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate incident attributes and deterministically return selected & skipped SOP steps."""
    if not isinstance(incident, dict):
        raise ValueError("incident must be a dict.")

    active_rules = rules if rules is not None else DEFAULT_BRANCH_RULES
    if len(active_rules) > MAX_PLAYBOOK_STEPS:
        raise ValueError(f"Playbook exceeds maximum step limit ({MAX_PLAYBOOK_STEPS}).")

    seen_ids: set[str] = set()
    selected_steps: list[dict[str, Any]] = []
    skipped_steps: list[dict[str, Any]] = []

    for rule in active_rules:
        if not isinstance(rule, dict):
            raise ValueError("Each playbook rule must be a dict.")
        step_id = str(rule.get("step_id") or "").strip()
        if not step_id:
            raise ValueError("Playbook step missing step_id.")
        if step_id in seen_ids:
            raise ValueError(f"Duplicate or circular step_id detected: {step_id}")
        seen_ids.add(step_id)

        condition = rule.get("condition") or {}
        if not isinstance(condition, dict):
            raise ValueError(f"Invalid condition on step '{step_id}'.")

        matched, reason = _matches_condition(condition, incident)
        entry = {
            "step_id": step_id,
            "title": str(rule.get("title") or step_id),
            "mandatory": bool(rule.get("mandatory", True)),
            "branch_reason": reason,
        }
        if matched:
            selected_steps.append(entry)
        else:
            skipped_steps.append(entry)

    return {
        "incident_id": incident.get("incident_id"),
        "selected_count": len(selected_steps),
        "skipped_count": len(skipped_steps),
        "selected_steps": selected_steps,
        "skipped_steps": skipped_steps,
    }


def record_step_execution_audit(
    audit_log: list[dict[str, Any]],
    *,
    execution_id: str,
    step_id: str,
    actor_id: str,
    status: str,
    notes: str = "",
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """Append an immutable step-execution audit record and return it."""
    valid_statuses = {"started", "completed", "failed", "skipped"}
    norm_status = (status or "").strip().lower()
    if norm_status not in valid_statuses:
        raise ValueError(f"Invalid step status '{status}'. Must be one of {sorted(valid_statuses)}.")
    if not execution_id.strip() or not step_id.strip() or not actor_id.strip():
        raise ValueError("execution_id, step_id, and actor_id are required.")

    ts = timestamp or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    record = {
        "execution_id": execution_id.strip(),
        "step_id": step_id.strip(),
        "actor_id": actor_id.strip(),
        "status": norm_status,
        "notes": (notes or "").strip(),
        "timestamp": ts.isoformat(),
    }
    audit_log.append(record)
    return record
