"""Tests for SIM-Swap & Account Takeover Early Warning Center."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import sim_swap_warning as ss_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.sim_swap_warning_service import reset_sim_swap_store

USER_A_TOKEN = "simswap-user-a-token-0123456789abcdef"
USER_B_TOKEN = "simswap-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_sim_swap_store()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "ss-user-a", "role": "citizen", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "ss-user-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    ss_router.warning_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    reset_sim_swap_store()


@pytest.fixture
def client():
    return TestClient(app)


def test_auth_required_and_event_dedup_and_secret_stripping(client):
    assert client.get("/api/sim-swap-warning/overview").status_code == 401
    headers = {"Authorization": f"Bearer {USER_A_TOKEN}"}

    ev1 = client.post(
        "/api/sim-swap-warning/events",
        json={
            "event_type": "sim_replacement_reported",
            "timestamp": "2026-12-24T10:00:00Z",
            "metadata": {"carrier_note": "SMS received", "otp": "123456", "password": "secret"},
        },
        headers=headers,
    )
    assert ev1.status_code == 201
    assert "otp" not in ev1.json()["metadata"]
    assert "password" not in ev1.json()["metadata"]
    assert ev1.json()["duplicate"] is False

    # Duplicate event ignored
    ev2 = client.post(
        "/api/sim-swap-warning/events",
        json={
            "event_type": "sim_replacement_reported",
            "timestamp": "2026-12-24T10:00:00Z",
        },
        headers=headers,
    )
    assert ev2.status_code == 201
    assert ev2.json()["duplicate"] is True


def test_correlation_patterns_alert_dedup_and_isolation(client):
    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {USER_B_TOKEN}"}

    # Pattern 1: SIM replacement -> password reset
    client.post(
        "/api/sim-swap-warning/events",
        json={"event_type": "sim_replacement_reported", "timestamp": "2026-12-24T10:00:00Z"},
        headers=headers_a,
    )
    client.post(
        "/api/sim-swap-warning/events",
        json={"event_type": "password_reset_request", "timestamp": "2026-12-24T10:20:00Z"},
        headers=headers_a,
    )
    # Pattern 2 & 5: Network loss + failures -> new device login
    client.post(
        "/api/sim-swap-warning/events",
        json={"event_type": "network_loss_reported", "timestamp": "2026-12-24T10:05:00Z"},
        headers=headers_a,
    )
    client.post(
        "/api/sim-swap-warning/events",
        json={"event_type": "new_device_login", "timestamp": "2026-12-24T10:30:00Z"},
        headers=headers_a,
    )

    res1 = client.post("/api/sim-swap-warning/analyze", json={}, headers=headers_a)
    assert res1.status_code == 200
    patterns = {c["pattern"] for c in res1.json()["correlations"]}
    assert "sim_swap_recovery" in patterns
    assert "connectivity_loss_login" in patterns
    alert_count_1 = len(res1.json()["alerts"])
    assert alert_count_1 >= 2

    # Running analyze again does not duplicate alerts
    res2 = client.post("/api/sim-swap-warning/analyze", json={}, headers=headers_a)
    assert len(res2.json()["alerts"]) == alert_count_1

    alert_id = res1.json()["alerts"][0]["alert_id"]
    # User B cannot view or modify User A's alerts
    assert client.get("/api/sim-swap-warning/alerts", headers=headers_b).json()["total"] == 0
    assert (
        client.patch(
            f"/api/sim-swap-warning/alerts/{alert_id}",
            json={"status": "acknowledged"},
            headers=headers_b,
        ).status_code
        == 404
    )

    # User A can acknowledge alert and view real overview stats
    upd = client.patch(
        f"/api/sim-swap-warning/alerts/{alert_id}",
        json={"status": "acknowledged"},
        headers=headers_a,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "acknowledged"

    overview = client.get("/api/sim-swap-warning/overview", headers=headers_a)
    assert overview.status_code == 200
    assert overview.json()["stats"]["total_events"] == 4
    assert overview.json()["carrier_integration_status"] == "not_configured"
