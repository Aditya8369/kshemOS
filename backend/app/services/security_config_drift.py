"""Versioned security configuration baselines and drift detection."""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from app.services import audit
from app.services.policy_engine import policy_engine


_lock = threading.RLock()
_baselines: dict[str, list[dict[str, Any]]] = {}
_reports: dict[str, dict[str, Any]] = {}
_assessments: list[dict[str, Any]] = []

_SECRET_MARKERS = (
    "password", "passwd", "secret", "token", "api_key",
    "private_key", "authorization", "cookie", "credential",
)


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_sensitive(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(marker in normalized for marker in _SECRET_MARKERS)


def _safe_snapshot(value: Any, path: str = "") -> Any:
    """Replace secret values with one-way fingerprints."""
    if isinstance(value, dict):
        result = {}
        for key, item in sorted(value.items()):
            key_path = f"{path}.{key}" if path else str(key)
            if _is_sensitive(str(key)):
                raw = json.dumps(item, sort_keys=True, default=str).encode()
                result[str(key)] = {
                    "__secret_fingerprint": hashlib.sha256(raw).hexdigest()
                }
            else:
                result[str(key)] = _safe_snapshot(item, key_path)
        return result

    if isinstance(value, list):
        return [
            _safe_snapshot(item, f"{path}[{index}]")
            for index, item in enumerate(value)
        ]

    return deepcopy(value)


def _public_value(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__secret_fingerprint"}:
            return "[REDACTED]"
        return {key: _public_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_public_value(item) for item in value]
    return value


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {}
    if isinstance(value, dict):
        # Keep secret fingerprints atomic so the public response layer can
        # recognize and replace the complete marker with "[REDACTED]".
        if set(value) == {"__secret_fingerprint"}:
            result[prefix] = value
            return result
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(item, (dict, list)):
                result.update(_flatten(item, path))
            else:
                result[path] = item
    elif isinstance(value, list):
        for index, item in enumerate(value):
            result.update(_flatten(item, f"{prefix}[{index}]"))
    else:
        result[prefix] = value
    return result


def _current_snapshot() -> dict[str, Any]:
    with policy_engine.lock:
        active = deepcopy(policy_engine.active)
    return _safe_snapshot(active)


def create_baseline(
    *,
    name: str,
    actor_id: str,
    actor_role: str,
    description: str | None = None,
) -> dict[str, Any]:
    # Re-sanitize snapshots because callers/tests may replace the snapshot provider.
    snapshot = _safe_snapshot(_current_snapshot())

    with _lock:
        versions = _baselines.setdefault(name, [])
        baseline = {
            "baseline_id": str(uuid.uuid4()),
            "name": name,
            "version": len(versions) + 1,
            "description": description,
            "created_at": _timestamp(),
            "created_by": actor_id,
            "policy_version": snapshot.get("version"),
            "snapshot": snapshot,
        }
        versions.append(baseline)

    audit.record_event(
        actor_id=actor_id,
        actor_role=actor_role,
        action="security_config.baseline.created",
        resource_type="security_config_baseline",
        resource_id=baseline["baseline_id"],
        outcome="success",
        source="security_config_drift",
        metadata={"name": name, "baseline_version": baseline["version"]},
    )
    return _public_baseline(baseline)


def _public_baseline(baseline: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(baseline)
    result["snapshot"] = _public_value(result["snapshot"])
    return result


def list_baselines() -> list[dict[str, Any]]:
    with _lock:
        return [
            _public_baseline(version)
            for versions in _baselines.values()
            for version in versions
        ]


def get_baseline(baseline_id: str) -> dict[str, Any] | None:
    with _lock:
        for versions in _baselines.values():
            for baseline in versions:
                if baseline["baseline_id"] == baseline_id:
                    return _public_baseline(baseline)
    return None


def detect_drift(
    *,
    baseline_id: str,
    actor_id: str,
    actor_role: str,
) -> dict[str, Any] | None:
    with _lock:
        baseline = next(
            (
                item
                for versions in _baselines.values()
                for item in versions
                if item["baseline_id"] == baseline_id
            ),
            None,
        )
        if baseline is None:
            return None
        baseline_snapshot = deepcopy(baseline["snapshot"])

    current = _safe_snapshot(_current_snapshot())
    before = _flatten(baseline_snapshot)
    after = _flatten(current)

    changes = []
    for setting in sorted(set(before) | set(after)):
        if setting not in before:
            change_type = "added"
            old_value = None
            new_value = after[setting]
        elif setting not in after:
            change_type = "removed"
            old_value = before[setting]
            new_value = None
        elif before[setting] != after[setting]:
            change_type = "modified"
            old_value = before[setting]
            new_value = after[setting]
        else:
            continue

        changes.append({
            "setting": setting,
            "change_type": change_type,
            "previous_value": _public_value(old_value),
            "current_value": _public_value(new_value),
        })

    report = {
        "report_id": str(uuid.uuid4()),
        "baseline_id": baseline_id,
        "baseline_name": baseline["name"],
        "baseline_version": baseline["version"],
        "detected_at": _timestamp(),
        "detected_by": actor_id,
        "detected_by_role": actor_role,
        "change_count": len(changes),
        "has_drift": bool(changes),
        "changes": changes,
        "classification": "unclassified",
        "classified_at": None,
        "classified_by": None,
        "classification_note": None,
    }

    with _lock:
        _reports[report["report_id"]] = report

    audit.record_event(
        actor_id=actor_id,
        actor_role=actor_role,
        action="security_config.drift.detected",
        resource_type="security_config_drift_report",
        resource_id=report["report_id"],
        outcome="success",
        source="security_config_drift",
        metadata={
            "baseline_id": baseline_id,
            "change_count": len(changes),
        },
    )
    return _public_value(deepcopy(report))


def list_reports() -> list[dict[str, Any]]:
    with _lock:
        return [_public_value(deepcopy(report)) for report in _reports.values()]


def get_report(report_id: str) -> dict[str, Any] | None:
    with _lock:
        report = _reports.get(report_id)
        return _public_value(deepcopy(report)) if report else None


def classify_report(
    *,
    report_id: str,
    classification: str,
    actor_id: str,
    actor_role: str,
    note: str | None = None,
) -> dict[str, Any] | None:
    if classification not in {"approved", "unexpected"}:
        raise ValueError("Invalid classification")

    with _lock:
        report = _reports.get(report_id)
        if report is None:
            return None

        report["classification"] = classification
        report["classified_at"] = _timestamp()
        report["classified_by"] = actor_id
        report["classification_note"] = note
        result = _public_value(deepcopy(report))

    audit.record_event(
        actor_id=actor_id,
        actor_role=actor_role,
        action="security_config.drift.classified",
        resource_type="security_config_drift_report",
        resource_id=report_id,
        outcome="success",
        source="security_config_drift",
        metadata={"classification": classification},
    )
    return result


def reset_state() -> None:
    """Reset in-memory state for isolated tests."""
    with _lock:
        _baselines.clear()
        _reports.clear()
        _assessments.clear()


def assess_security_configuration() -> dict[str, Any]:
    """Evaluate the active policy snapshot and retain a redacted assessment history."""
    snapshot = _safe_snapshot(_current_snapshot())
    rules = snapshot.get("rules")
    issues: list[dict[str, str]] = []
    if not isinstance(rules, list) or not rules:
        issues.append({
            "severity": "critical",
            "setting": "rules",
            "message": "No active policy rules are configured.",
            "recommendation": "Restore and review the approved policy rule set.",
        })
    else:
        for index, rule in enumerate(rules):
            if not isinstance(rule, dict) or not rule.get("roles"):
                issues.append({
                    "severity": "high",
                    "setting": f"rules[{index}].roles",
                    "message": "A policy rule has no authorized roles.",
                    "recommendation": "Assign explicit least-privilege roles to this rule.",
                })
    summary = {level: sum(issue["severity"] == level for issue in issues)
               for level in ("critical", "high", "medium", "low")}
    assessment = {
        "assessment_id": str(uuid.uuid4()),
        "assessed_at": _timestamp(),
        "status": "unhealthy" if issues else "healthy",
        "issue_count": len(issues),
        "severity_summary": summary,
        "issues": issues,
    }
    with _lock:
        _assessments.append(deepcopy(assessment))
    return _public_value(deepcopy(assessment))


def list_security_assessments() -> list[dict[str, Any]]:
    with _lock:
        return [_public_value(deepcopy(item)) for item in _assessments]
