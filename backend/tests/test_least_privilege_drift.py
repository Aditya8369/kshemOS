import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.least_privilege_drift import (  # noqa: E402
    detect_least_privilege_drift,
    export_role_matrix,
)


def test_flags_over_privileged_principals_and_stale_elevated_sessions():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    baselines = {
        "analyst": ["cases:read", "alerts:read"],
        "admin": ["cases:read", "cases:write", "alerts:read", "users:manage"],
    }
    principals = [
        {"principal_id": "u1", "role": "analyst", "granted_scopes": ["cases:read", "alerts:read", "users:manage"]},
        {"principal_id": "u2", "role": "analyst", "granted_scopes": ["cases:read", "alerts:read"]},
        {"principal_id": "u3", "role": "mystery_role", "granted_scopes": ["cases:write"]},
    ]
    sessions = [
        {
            "session_id": "s1",
            "principal_id": "u1",
            "role": "analyst",
            "scopes": ["cases:read", "users:manage"],
            "elevated": True,
            "last_seen_at": (now - timedelta(hours=36)).isoformat(),
        },
        {
            "session_id": "s2",
            "principal_id": "u2",
            "role": "analyst",
            "scopes": ["cases:read"],
            "elevated": False,
            "last_seen_at": (now - timedelta(hours=72)).isoformat(),
        },
    ]

    report = detect_least_privilege_drift(
        principals=principals,
        role_baselines=baselines,
        sessions=sessions,
        stale_session_hours=24.0,
        reference_time=now,
    )

    assert report["over_privileged_count"] == 1
    assert report["unknown_role_count"] == 1
    assert report["stale_elevated_session_count"] == 1
    findings_by_id = {f["principal_id"]: f for f in report["principal_findings"]}
    assert findings_by_id["u1"]["excess_scopes"] == ["users:manage"]
    assert findings_by_id["u3"]["status"] == "unknown_role"
    assert report["stale_elevated_sessions"][0]["session_id"] == "s1"


def test_role_matrix_export_is_deterministic_and_requires_valid_baseline():
    matrix = export_role_matrix({"b_role": ["z", "a"], "a_role": ["a", "m"]})
    assert matrix["roles"] == ["a_role", "b_role"]
    assert matrix["all_scopes"] == ["a", "m", "z"]
    assert matrix["matrix"]["a_role"] == {"a": True, "m": True, "z": False}
    assert matrix["matrix"]["b_role"] == {"a": True, "m": False, "z": True}

    with pytest.raises(ValueError):
        detect_least_privilege_drift([], {})
