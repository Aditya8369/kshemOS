"""Tests for Android Permission Abuse & Spyware Risk Auditor."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import permission_auditor as pa_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.permission_auditor_service import (
    MAX_REPORT_BYTES,
    analyze_permission_report,
    reset_auditor_store,
)

USER_A_TOKEN = "permaud-user-a-token-0123456789abcdef"
USER_B_TOKEN = "permaud-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_auditor_store()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "pa-user-a", "role": "citizen", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "pa-user-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    pa_router.auditor_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    reset_auditor_store()


@pytest.fixture
def client():
    return TestClient(app)


SAMPLE_REPORT = {
    "device": {"platform": "Android"},
    "applications": [
        {
            "appName": "Suspect Utility",
            "packageName": "com.unknown.utility",
            "requestedPermissions": [
                "android.permission.BIND_ACCESSIBILITY_SERVICE",
                "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE",
                "android.permission.READ_SMS",
                "android.permission.READ_CONTACTS",
                "android.permission.INTERNET",
            ],
            "grantedPermissions": [
                "android.permission.BIND_ACCESSIBILITY_SERVICE",
                "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE",
                "android.permission.READ_SMS",
                "android.permission.READ_CONTACTS",
                "android.permission.INTERNET",
                "android.permission.READ_SMS",  # duplicate
            ],
        },
        {
            "appName": "Simple Notes",
            "packageName": "com.example.notes",
            "requestedPermissions": ["android.permission.INTERNET"],
            "grantedPermissions": [],
        },
    ],
}


def test_classification_combinations_and_scoring():
    res = analyze_permission_report(json.dumps(SAMPLE_REPORT).encode("utf-8"))
    assert res["summary"]["total_applications"] == 2
    assert res["summary"]["high_risk_applications"] == 1

    suspect = res["applications"][0]
    assert suspect["granted_count"] == 5  # deduplicated
    assert suspect["risk_level"] in {"High", "Critical"}
    rule_ids = {f["rule_id"] for f in suspect["findings"]}
    assert "accessibility_plus_notification" in rule_ids
    assert "sms_contacts_internet" in rule_ids

    notes = res["applications"][1]
    assert notes["risk_level"] == "Low"


def test_validation_rejects_malformed_and_oversized_reports():
    with pytest.raises(ValueError):
        analyze_permission_report(b"{not-json")
    with pytest.raises(ValueError):
        analyze_permission_report(b"A" * (MAX_REPORT_BYTES + 1))


def test_api_upload_history_isolation_and_delete(client):
    assert client.get("/api/permission-auditor/rules").status_code == 200
    assert client.get("/api/permission-auditor/history").status_code == 401

    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {USER_B_TOKEN}"}

    bad = client.post(
        "/api/permission-auditor/analyze",
        files={"file": ("report.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400

    ok = client.post(
        "/api/permission-auditor/analyze",
        files={"file": ("android.json", json.dumps(SAMPLE_REPORT).encode("utf-8"), "application/json")},
        headers=headers_a,
    )
    assert ok.status_code == 200
    aid = ok.json()["analysis_id"]

    # Isolation
    assert client.get("/api/permission-auditor/history", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/permission-auditor/{aid}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/permission-auditor/{aid}", headers=headers_b).status_code == 404

    # Owner can view & delete
    assert client.get(f"/api/permission-auditor/{aid}", headers=headers_a).status_code == 200
    assert client.delete(f"/api/permission-auditor/{aid}", headers=headers_a).status_code == 200
    assert client.get("/api/permission-auditor/history", headers=headers_a).json()["total"] == 0
