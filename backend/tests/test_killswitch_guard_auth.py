"""Regression #740: emergency killswitch guard must use verified principal, not X-Actor-Id."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'ks.db'}")
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def _principal(officer_id: str, role: str = "officer"):
    return Principal(role=role, subject=officer_id, officer_id=officer_id)


def test_anonymous_cannot_activate_or_approve_killswitch():
    client = TestClient(app)
    assert client.post(
        "/api/emergency-killswitch/guard/ks-auth/activate",
        json={"reason": "unauth"},
        headers={"X-Actor-Id": "FORGED-A"},
    ).status_code == 401
    assert client.post(
        "/api/emergency-killswitch/guard/ks-auth/approve-release",
        headers={"X-Actor-Id": "FORGED-B"},
    ).status_code == 401
    assert client.post("/api/emergency-killswitch/reset").status_code == 401


def test_actor_identity_comes_from_verified_principal():
    client = TestClient(app)
    app.dependency_overrides[get_current_principal] = lambda: _principal("OFF-VERIFIED-A")
    forged = {"X-Actor-Id": "FORGED-SOMEONE"}

    r = client.post(
        "/api/emergency-killswitch/guard/ks-auth/activate",
        json={"reason": "verified activation"},
        headers=forged,
    )
    assert r.status_code == 200
    state = client.get("/api/emergency-killswitch/guard/ks-auth").json()
    assert state["requested_by"] == "OFF-VERIFIED-A"

    # Self-approval must be blocked even when the caller forges a different header.
    r = client.post(
        "/api/emergency-killswitch/guard/ks-auth/request-release",
        json={"reason": "release"},
        headers=forged,
    )
    assert r.status_code == 200
    r = client.post(
        "/api/emergency-killswitch/guard/ks-auth/approve-release",
        headers=forged,
    )
    assert r.status_code == 403

    # A third verified principal completes the dual-control quorum (2 approvals).
    app.dependency_overrides[get_current_principal] = lambda: _principal("OFF-VERIFIED-B")
    r = client.post("/api/emergency-killswitch/guard/ks-auth/approve-release", headers=forged)
    assert r.status_code == 200
    assert r.json()["status"] == "RELEASE_REQUESTED"
    app.dependency_overrides[get_current_principal] = lambda: _principal("OFF-VERIFIED-C")
    r = client.post("/api/emergency-killswitch/guard/ks-auth/approve-release", headers=forged)
    assert r.status_code == 200
    assert r.json()["status"] == "INACTIVE"
