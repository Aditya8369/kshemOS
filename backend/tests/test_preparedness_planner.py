"""Tests for Digital Emergency Preparedness Planner."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import preparedness as prep_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.preparedness_service import reset_preparedness_store

USER_A_TOKEN = "prep-user-a-token-0123456789abcdef"
USER_B_TOKEN = "prep-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_preparedness_store()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "prep-user-a", "role": "citizen", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "prep-user-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    prep_router.preparedness_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    reset_preparedness_store()


@pytest.fixture
def client():
    return TestClient(app)


def test_auth_required_and_secret_fields_rejected(client):
    assert client.get("/api/preparedness/dashboard").status_code == 401
    assert client.get("/api/preparedness/export").status_code == 401

    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    bad = client.post(
        "/api/preparedness/assets",
        json={"name": "Primary Email", "category": "email", "password": "should-be-rejected"},
        headers=headers_a,
    )
    assert bad.status_code == 400


def test_asset_crud_plans_scoring_export_and_user_isolation(client):
    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {USER_B_TOKEN}"}

    # Create asset
    created = client.post(
        "/api/preparedness/assets",
        json={
            "name": "Primary Gmail",
            "category": "email",
            "identifier": "rahul@example.com",
            "recovery_email": "backup@example.com",
            "recovery_phone": "+919876543210",
            "recovery_configured": True,
            "mfa_enabled": True,
            "importance": "critical",
        },
        headers=headers_a,
    )
    assert created.status_code == 201
    asset_id = created.json()["id"]

    # Duplicate prevented
    dup = client.post(
        "/api/preparedness/assets",
        json={"name": "Primary Gmail", "category": "email"},
        headers=headers_a,
    )
    assert dup.status_code == 400

    # User B cannot access/update/delete User A's asset
    assert client.get("/api/preparedness/assets", headers=headers_b).json()["total"] == 0
    assert client.put(f"/api/preparedness/assets/{asset_id}", json={"mfa_enabled": False}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/preparedness/assets/{asset_id}", headers=headers_b).status_code == 404

    # Update plan progress
    prog = client.put(
        "/api/preparedness/plans/sim_swap_ato/progress",
        json={"completed_item_ids": ["ss_1", "ss_2", "ss_3"], "notes": "All set"},
        headers=headers_a,
    )
    assert prog.status_code == 200
    assert prog.json()["is_complete"] is True

    # Record review
    rev = client.post("/api/preparedness/reviews", json={"notes": "Quarterly review done"}, headers=headers_a)
    assert rev.status_code == 201

    # Dashboard reflects real data
    dash = client.get("/api/preparedness/dashboard", headers=headers_a)
    assert dash.status_code == 200
    assert dash.json()["total_assets"] == 1
    assert dash.json()["completed_plans"] == 1
    assert dash.json()["preparedness_score"] > 0
    assert dash.json()["last_review_at"] is not None

    # Export masks sensitive identifiers
    exp = client.get("/api/preparedness/export", headers=headers_a)
    assert exp.status_code == 200
    assert exp.json()["assets"][0]["identifier_masked"] != "rahul@example.com"
    assert exp.json()["assets"][0]["recovery_phone_masked"].endswith("3210")
