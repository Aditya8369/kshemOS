"""
HTTP route coverage for /api/cooloff/* (issue #385).

The cooloff_guard router + policy service existed complete but were never
registered, so evaluate / guardian-check / resolve all 404'd.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_cooloff_full_flow_routes(client):
    """evaluate -> guardian-check -> resolve round-trip over HTTP."""
    evaluated = client.post(
        "/api/cooloff/evaluate",
        json={
            "amount_inr": 250000,
            "beneficiary_name": "Unknown Beneficiary",
            "beneficiary_vpa_or_account": "verify.rbi.pool@icici",
            "is_first_time_beneficiary": True,
            "on_active_call": True,
            "instructed_urgency": True,
            "asked_for_secrecy": True,
            "liquidating_savings_or_fd": True,
            "transfer_reason": "Urgent RBI verification payment",
        },
    )
    assert evaluated.status_code == 200
    session_id = evaluated.json()["session_id"]
    assert session_id.startswith("CLF-")

    checked = client.post(
        f"/api/cooloff/{session_id}/guardian-check",
        json={"guardian_name": "Meera Nair", "guardian_phone": "+91-9000000001"},
    )
    assert checked.status_code == 200

    resolved = client.post(
        f"/api/cooloff/{session_id}/resolve",
        json={"action": "proceed", "guardian_confirmed": True},
    )
    assert resolved.status_code == 200


def test_cooloff_guardian_check_unknown_session_400(client):
    """Guardian-check on an unknown session surfaces the service ValueError as 400."""
    response = client.post(
        "/api/cooloff/CLF-NOPE/guardian-check",
        json={"guardian_name": "Meera Nair", "guardian_phone": "+91-9000000001"},
    )
    assert response.status_code == 400
