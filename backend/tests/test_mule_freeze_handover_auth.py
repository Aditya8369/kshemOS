"""Regression #1019: mule_freeze and shift_handover mutating endpoints require verified roles."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal
from app.services import mule_freeze
from app.services.handover_digest import _OPEN_SHIFT_INCIDENTS


@pytest.fixture(autouse=True)
def _clean_state():
    mule_freeze.reset()
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()
    mule_freeze.reset()


DISPATCH_PAYLOAD = {
    "incident_id": "INC-AUTH-1019",
    "suspect_vpa": "suspect.mule@ybl",
    "utr_number": "998877665544",
    "transaction_amount": 55000.0,
    "officer_badge_id": "FORGED-BADGE",
    "officer_name": "Inspector Test",
}


def test_anonymous_rejected_on_mule_freeze_and_handover_mutations():
    client = TestClient(app)
    assert client.post("/api/mule-freeze/dispatch", json=DISPATCH_PAYLOAD).status_code == 401
    assert client.post(
        "/api/mule-freeze/requests/FRZ-1/acknowledge",
        json={"bank_nodal_ref": "REF-1", "freeze_outcome": "FROZEN"},
    ).status_code == 401
    assert client.post(
        "/api/mule-freeze/requests/FRZ-1/revoke",
        json={"revoking_officer_badge_id": "FORGED", "revocation_reason": "test"},
    ).status_code == 401
    assert client.post("/api/handover/briefing", json={}).status_code == 401
    assert client.post(
        f"/api/handover/incidents/{_OPEN_SHIFT_INCIDENTS[0]['incident_id']}/acknowledge",
        json={"officer_name": "PI Test"},
    ).status_code == 401


def test_citizen_role_forbidden_on_mutations():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="citizen", subject="CIT-1"
    )
    client = TestClient(app)
    assert client.post("/api/mule-freeze/dispatch", json=DISPATCH_PAYLOAD).status_code == 403
    assert client.post("/api/handover/briefing", json={}).status_code == 403


def test_officer_can_dispatch_with_verified_badge_but_cannot_revoke():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-VERIFIED", officer_id="OFF-VERIFIED"
    )
    client = TestClient(app)
    dispatched = client.post("/api/mule-freeze/dispatch", json=DISPATCH_PAYLOAD)
    assert dispatched.status_code == 200
    body = dispatched.json()
    assert body["officer_badge_id"] == "OFF-VERIFIED"
    freeze_id = body["freeze_id"]

    assert client.post(
        f"/api/mule-freeze/requests/{freeze_id}/revoke",
        json={"revoking_officer_badge_id": "FORGED", "revocation_reason": "test"},
    ).status_code == 403
    assert client.post(
        f"/api/mule-freeze/requests/{freeze_id}/acknowledge",
        json={"bank_nodal_ref": "REF-1", "freeze_outcome": "FROZEN"},
    ).status_code == 403


def test_bank_acknowledges_and_commander_revokes_with_verified_badge():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    freeze_id = client.post("/api/mule-freeze/dispatch", json=DISPATCH_PAYLOAD).json()["freeze_id"]

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="bank", subject="BANK-NODAL-1"
    )
    ack = client.post(
        f"/api/mule-freeze/requests/{freeze_id}/acknowledge",
        json={"bank_nodal_ref": "BANK-ACK-99", "freeze_outcome": "FROZEN"},
    )
    assert ack.status_code == 200

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="commander", subject="CMD-VERIFIED", officer_id="CMD-VERIFIED"
    )
    rev = client.post(
        f"/api/mule-freeze/requests/{freeze_id}/revoke",
        json={"revoking_officer_badge_id": "FORGED", "revocation_reason": "Cleared"},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "REVOKED"
