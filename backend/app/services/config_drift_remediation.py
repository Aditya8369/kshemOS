"""Deterministic security configuration baseline comparison & remediation diff generator."""

from __future__ import annotations

from typing import Any

_CRITICAL_KEYS = {
    "auth_enabled",
    "enforce_auth",
    "cors_allow_origins",
    "cors_allow_credentials",
    "tls_enabled",
    "hsts_enabled",
    "rate_limit_enabled",
    "strict_auth_config",
}

_SECRET_MARKERS = ("secret", "password", "token", "api_key", "private_key")


def _mask_if_secret(key: str, value: Any) -> Any:
    if any(m in key.lower() for m in _SECRET_MARKERS):
        return "[REDACTED]"
    return value


def _is_critical_drift(key: str, baseline_val: Any, live_val: Any) -> bool:
    lk = key.lower()
    if lk in {"auth_enabled", "enforce_auth", "tls_enabled", "hsts_enabled", "rate_limit_enabled", "strict_auth_config"}:
        return bool(baseline_val) and not bool(live_val)
    if lk == "cors_allow_origins":
        if isinstance(live_val, list) and "*" in live_val:
            return True
        if isinstance(live_val, str) and live_val.strip() == "*":
            return True
    if lk in _CRITICAL_KEYS and baseline_val != live_val:
        return True
    return False


def generate_remediation_diff(
    baseline: dict[str, Any],
    live: dict[str, Any],
) -> dict[str, Any]:
    """Compare baseline vs live security config deterministically without mutating inputs."""
    if not isinstance(baseline, dict) or not isinstance(live, dict):
        raise ValueError("baseline and live configurations must be JSON objects")

    all_keys = sorted(set(baseline.keys()) | set(live.keys()))
    drifts: list[dict[str, Any]] = []

    for key in all_keys:
        in_base = key in baseline
        in_live = key in live
        b_val = baseline.get(key)
        l_val = live.get(key)

        if in_base and in_live and b_val == l_val:
            continue

        if not in_live:
            change_type = "removed"
            severity = "critical" if key.lower() in _CRITICAL_KEYS else "warning"
            hint = f"Restore missing setting '{key}' to baseline value."
        elif not in_base:
            change_type = "added"
            severity = "critical" if _is_critical_drift(key, None, l_val) else "warning"
            hint = f"Review or remove unexpected setting '{key}'."
        else:
            change_type = "modified"
            severity = "critical" if _is_critical_drift(key, b_val, l_val) else "warning"
            hint = f"Revert '{key}' to approved baseline value."

        drifts.append(
            {
                "key": key,
                "change_type": change_type,
                "severity": severity,
                "baseline_value": _mask_if_secret(key, b_val) if in_base else None,
                "live_value": _mask_if_secret(key, l_val) if in_live else None,
                "remediation_hint": hint,
            }
        )

    critical_count = sum(1 for d in drifts if d["severity"] == "critical")
    warning_count = sum(1 for d in drifts if d["severity"] == "warning")

    return {
        "drift_detected": bool(drifts),
        "total_drifts": len(drifts),
        "critical_count": critical_count,
        "warning_count": warning_count,
        "overall_status": "critical_drift" if critical_count else ("warning_drift" if warning_count else "compliant"),
        "drifts": drifts,
    }
