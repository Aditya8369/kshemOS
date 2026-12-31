"""Unit and API tests for security config drift remediation diff generator (#1120)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import security_config_drift
from app.services.config_drift_remediation import generate_remediation_diff
from app.services.jwt_auth_ratelimit import jwt_auth_service


def test_detects_critical_auth_cors_drift_and_redacts_secrets():
    baseline = {
        "auth_enabled": True,
        "cors_allow_origins": ["https://kshemos.gov.in"],
        "rate_limit_rpm": 60,
        "jwt_secret": "old-secret-value",
    }
    live = {
        "auth_enabled": False,
        "cors_allow_origins": ["*"],
        "rate_limit_rpm": 120,
        "jwt_secret": "new-secret-value",
    }
    diff = generate_remediation_diff(baseline, live)
    assert diff["drift_detected"] is True
    assert diff["overall_status"] == "critical_drift"
    assert diff["critical_count"] == 2
    assert diff["warning_count"] == 2
    assert "old-secret-value" not in str(diff)
    assert "new-secret-value" not in str(diff)

    clean = generate_remediation_diff(baseline, dict(baseline))
    assert clean["overall_status"] == "compliant"
    assert clean["drifts"] == []


def test_remediation_diff_api_requires_admin():
    test_app = FastAPI()
    test_app.include_router(security_config_drift.router)

    officer_token = jwt_auth_service.issue_token(subject="off-1", role="officer")
    client_officer = TestClient(test_app, headers={"Authorization": f"Bearer {officer_token}"})
    assert (
        client_officer.post(
            "/api/security-config/drift/remediation-diff",
            json={"baseline": {}, "live": {}},
        ).status_code
        == 403
    )

    admin_token = jwt_auth_service.issue_token(subject="admin-1", role="admin")
    client_admin = TestClient(test_app, headers={"Authorization": f"Bearer {admin_token}"})
    ok = client_admin.post(
        "/api/security-config/drift/remediation-diff",
        json={"baseline": {"tls_enabled": True}, "live": {"tls_enabled": False}},
    )
    assert ok.status_code == 200
    assert ok.json()["overall_status"] == "critical_drift"
