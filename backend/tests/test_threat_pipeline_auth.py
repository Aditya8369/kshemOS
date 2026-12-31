"""Regression #1042: threat-pipeline correlate/approve require verified principals."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture(autouse=True)
def _clean_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_anonymous_cannot_correlate_or_approve():
    client = TestClient(app)
    assert client.post("/api/pipeline/correlate", json={"transcript": "x"}).status_code == 401
    assert client.post(
        "/api/pipeline/proposals/ANY/approve",
        json={"officer_id": "FORGED"},
    ).status_code == 401


def test_officer_can_correlate_but_cannot_approve():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    r = client.post("/api/pipeline/correlate", json={"transcript": "test threat"})
    assert r.status_code == 200
    r2 = client.post(
        "/api/pipeline/proposals/ANY/approve", json={"officer_id": "FORGED"}
    )
    assert r2.status_code == 403


def test_supervisor_approval_uses_verified_identity():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    created = client.post("/api/pipeline/correlate", json={"transcript": "test threat"})
    assert created.status_code == 200

    # Seed a staged proposal directly (correlate only stages on high-risk signals).
    from app.services import threat_pipeline

    pid = "PROP-TEST-1042"
    threat_pipeline._proposals[pid] = {
        "proposal_id": pid,
        "incident_id": "INC-1042",
        "jurisdiction": "Central Zone",
        "action_type": "CFCFRMS_1930_FREEZE_STAGE",
        "requires_human_approval": True,
        "status": "PENDING_HUMAN_APPROVAL",
        "utr_number": "UTR1042",
        "beneficiary_ifsc": "SBIN0000001",
        "fused_probability": 0.9,
        "created_at": "2026-12-29T00:00:00+00:00",
        "approved_by": None,
        "outbox_receipt": None,
    }

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="supervisor", subject="SUP-VERIFIED", officer_id="SUP-VERIFIED"
    )
    r = client.post(
        f"/api/pipeline/proposals/{pid}/approve",
        json={"officer_id": "FORGED-ANYWAY"},
    )
    assert r.status_code == 200
    assert r.json()["approved_by"] == "SUP-VERIFIED"
