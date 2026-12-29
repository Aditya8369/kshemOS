"""Unit and API tests for SIM-swap & silent call-forwarding correlation engine (#1118)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import sim_hijack_guard
from app.services.sim_forwarding_correlator import correlate_sim_and_forwarding


def test_combined_sim_swap_and_forwarding_escalates_to_critical():
    res = correlate_sim_and_forwarding(
        [
            {"event_id": "1", "event_type": "sim_swap", "timestamp": "2026-12-28T10:00:00Z"},
            {"event_id": "2", "event_type": "ussd", "ussd_code": "*401*9876543210#", "timestamp": "2026-12-28T10:20:00Z"},
            {"event_id": "3", "event_type": "high_value_transfer", "timestamp": "2026-12-28T10:25:00Z"},
            # Duplicate event_id ignored
            {"event_id": "1", "event_type": "sim_swap", "timestamp": "2026-12-28T10:00:00Z"},
        ],
        window_minutes=120,
    )
    assert res["severity"] == "critical"
    assert res["correlated_pair"] is True
    assert res["event_counts"]["sim_events"] == 1
    assert any("##002#" in step for step in res["remediation_steps"])


def test_single_signal_stays_below_critical():
    res = correlate_sim_and_forwarding(
        [{"event_id": "s1", "event_type": "sim_change", "timestamp": "2026-12-28T10:00:00Z"}]
    )
    assert res["severity"] == "low"
    assert res["correlated_pair"] is False


def test_sim_guard_correlate_endpoint():
    test_app = FastAPI()
    test_app.include_router(sim_hijack_guard.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/sim-guard/correlate",
        json={
            "events": [
                {"event_id": "a", "event_type": "sim_swap", "timestamp": "2026-12-28T10:00:00Z"},
                {"event_id": "b", "ussd_code": "*21#", "timestamp": "2026-12-28T10:10:00Z"},
            ]
        },
    )
    assert resp.status_code == 200
    assert resp.json()["severity"] == "critical"
