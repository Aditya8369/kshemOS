"""Unit and API tests for calibrated cyber preparedness scoring (#1008)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import preparedness
from app.services.jwt_auth_ratelimit import jwt_auth_service
from app.services.preparedness_calibration import evaluate_calibrated_preparedness


def test_calibrated_preparedness_prioritizes_critical_gaps():
    res = evaluate_calibrated_preparedness(
        {
            "mfa_readiness": False,
            "sim_lock_status": False,
            "upi_banking_hygiene": True,
            "device_permissions": True,
        }
    )
    assert res["readiness_score"] == 45
    assert res["risk_score"] == 55
    assert res["risk_band"] == "high"
    assert [r["pillar"] for r in res["remediation_plan"]] == ["mfa_readiness", "sim_lock_status"]
    assert res["remediation_plan"][0]["priority"] == "critical"

    full = evaluate_calibrated_preparedness(
        {
            "mfa_readiness": True,
            "sim_lock_status": True,
            "upi_banking_hygiene": True,
            "device_permissions": True,
        }
    )
    assert full["readiness_score"] == 100
    assert full["risk_band"] == "low"
    assert full["remediation_plan"] == []


def test_calibrated_preparedness_handles_empty_and_invalid_values():
    empty = evaluate_calibrated_preparedness({})
    assert empty["readiness_score"] == 0
    assert empty["risk_band"] == "critical"
    assert len(empty["missing_fields"]) == 4

    with pytest.raises(ValueError, match="must be a boolean"):
        evaluate_calibrated_preparedness({"mfa_readiness": "yes"})


def test_evaluate_calibrated_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(preparedness.router)
    token = jwt_auth_service.issue_token(subject="citizen-prep-1", role="citizen")
    client = TestClient(test_app, headers={"Authorization": f"Bearer {token}"})

    resp = client.post(
        "/api/preparedness/evaluate-calibrated",
        json={"responses": {"mfa_readiness": True, "sim_lock_status": False}},
    )
    assert resp.status_code == 200
    assert resp.json()["readiness_score"] == 30
    assert resp.json()["remediation_plan"][0]["pillar"] == "sim_lock_status"

    bad = client.post(
        "/api/preparedness/evaluate-calibrated",
        json={"responses": {"mfa_readiness": 123}},
    )
    assert bad.status_code == 422
