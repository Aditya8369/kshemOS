"""Least-privilege drift detection and deterministic role-to-scope matrix export.

Read-only analysis module: flags principals holding scopes outside their assigned
role baseline and stale elevated sessions without modifying any grants.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _parse_iso(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _norm_scopes(values: Any) -> set[str]:
    if not isinstance(values, (list, set, tuple)):
        return set()
    return {str(v).strip() for v in values if isinstance(v, str) and v.strip()}


def export_role_matrix(role_baselines: dict[str, list[str]]) -> dict[str, Any]:
    """Export a deterministic role-to-scope compliance matrix."""
    if not isinstance(role_baselines, dict):
        raise ValueError("role_baselines must be a mapping of role -> list of scopes.")

    normalized_roles: dict[str, list[str]] = {}
    all_scopes_set: set[str] = set()
    for role in sorted(role_baselines.keys()):
        scopes = sorted(_norm_scopes(role_baselines[role]))
        normalized_roles[role] = scopes
        all_scopes_set.update(scopes)

    all_scopes = sorted(all_scopes_set)
    matrix = {
        role: {scope: (scope in set(scopes)) for scope in all_scopes}
        for role, scopes in normalized_roles.items()
    }
    return {
        "roles": list(normalized_roles.keys()),
        "all_scopes": all_scopes,
        "role_scopes": normalized_roles,
        "matrix": matrix,
        "summary": {
            "role_count": len(normalized_roles),
            "unique_scope_count": len(all_scopes),
        },
    }


def detect_least_privilege_drift(
    principals: list[dict[str, Any]],
    role_baselines: dict[str, list[str]],
    sessions: list[dict[str, Any]] | None = None,
    *,
    stale_session_hours: float = 24.0,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Flag principals holding excess scopes and stale elevated sessions."""
    if not isinstance(role_baselines, dict) or not role_baselines:
        raise ValueError("role_baselines must be a non-empty mapping.")
    if stale_session_hours <= 0:
        raise ValueError("stale_session_hours must be positive.")

    ref_dt = reference_time or datetime.now(timezone.utc)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)

    baseline_map = {str(r).strip(): _norm_scopes(s) for r, s in role_baselines.items()}
    principal_findings: list[dict[str, Any]] = []
    principal_roles: dict[str, str] = {}

    for entry in sorted(principals or [], key=lambda p: str(p.get("principal_id") or "")):
        if not isinstance(entry, dict):
            continue
        pid = str(entry.get("principal_id") or "").strip()
        role = str(entry.get("role") or "").strip()
        granted = _norm_scopes(entry.get("granted_scopes", []))
        if not pid:
            continue
        principal_roles[pid] = role

        if role not in baseline_map:
            principal_findings.append(
                {
                    "principal_id": pid,
                    "role": role or "missing",
                    "status": "unknown_role",
                    "excess_scopes": sorted(granted),
                    "missing_baseline_scopes": [],
                    "remediation": "Assign an approved role baseline or revoke unrecognized grants.",
                }
            )
            continue

        expected = baseline_map[role]
        excess = sorted(granted - expected)
        missing = sorted(expected - granted)
        if excess:
            principal_findings.append(
                {
                    "principal_id": pid,
                    "role": role,
                    "status": "over_privileged",
                    "excess_scopes": excess,
                    "missing_baseline_scopes": missing,
                    "remediation": f"Review and revoke excess scope(s): {', '.join(excess)}.",
                }
            )
        elif missing:
            principal_findings.append(
                {
                    "principal_id": pid,
                    "role": role,
                    "status": "under_privileged",
                    "excess_scopes": [],
                    "missing_baseline_scopes": missing,
                    "remediation": f"Confirm whether missing baseline scope(s) are intentional: {', '.join(missing)}.",
                }
            )

    stale_elevated_sessions: list[dict[str, Any]] = []
    for sess in sorted(sessions or [], key=lambda s: str(s.get("session_id") or "")):
        if not isinstance(sess, dict):
            continue
        sid = str(sess.get("session_id") or "").strip()
        pid = str(sess.get("principal_id") or "").strip()
        role = str(sess.get("role") or principal_roles.get(pid, "")).strip()
        sess_scopes = _norm_scopes(sess.get("scopes", []))
        last_seen = _parse_iso(sess.get("last_seen_at"))
        is_elevated = bool(sess.get("elevated")) or (
            role in baseline_map and bool(sess_scopes - baseline_map[role])
        ) or bool(role and role not in baseline_map)
        if not is_elevated:
            continue
        if last_seen is None:
            age_hours = None
            is_stale = True
        else:
            age_hours = round(max(0.0, (ref_dt - last_seen).total_seconds() / 3600.0), 2)
            is_stale = age_hours >= stale_session_hours
        if is_stale:
            stale_elevated_sessions.append(
                {
                    "session_id": sid,
                    "principal_id": pid,
                    "role": role or "missing",
                    "age_hours": age_hours,
                    "elevated_scopes": sorted(sess_scopes),
                    "remediation": "Revoke stale elevated session after verifying owner activity.",
                }
            )

    return {
        "evaluated_principals": len(principals or []),
        "over_privileged_count": sum(1 for f in principal_findings if f["status"] == "over_privileged"),
        "unknown_role_count": sum(1 for f in principal_findings if f["status"] == "unknown_role"),
        "stale_elevated_session_count": len(stale_elevated_sessions),
        "principal_findings": principal_findings,
        "stale_elevated_sessions": stale_elevated_sessions,
        "role_matrix": export_role_matrix({k: sorted(v) for k, v in baseline_map.items()}),
    }
