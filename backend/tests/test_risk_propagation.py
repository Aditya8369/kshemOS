"""Tests for Scam Victim Risk Propagation Simulator."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import risk_propagation as rp_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.risk_propagation_service import reset_propagation_store

INV_A_TOKEN = "rprop-inv-a-token-0123456789abcdef"
INV_B_TOKEN = "rprop-inv-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_propagation_store()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                INV_A_TOKEN: {"subject": "rp-inv-a", "role": "officer", "jurisdictions": ["*"]},
                INV_B_TOKEN: {"subject": "rp-inv-b", "role": "officer", "jurisdictions": ["*"]},
            }
        ),
    )
    rp_router.rp_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    reset_propagation_store()


@pytest.fixture
def client():
    return TestClient(app)


def test_auth_propagation_cycles_what_if_and_isolation(client):
    assert client.get("/api/risk-propagation/simulations").status_code == 401
    headers_a = {"Authorization": f"Bearer {INV_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {INV_B_TOKEN}"}

    payload = {
        "title": "UPI Link Propagation",
        "source_entity_id": "inc-1",
        "incident_reference": "INC-2026-01",
        "max_depth": 3,
        "entities": [
            {"id": "inc-1", "entity_type": "scam_incident", "display_identifier": "INC-01"},
            {"id": "v-1", "entity_type": "victim", "display_identifier": "Victim A"},
            {"id": "ph-1", "entity_type": "phone", "display_identifier": "******1111"},
            {"id": "v-2", "entity_type": "victim", "display_identifier": "Contact B"},
            {"id": "v-3", "entity_type": "victim", "display_identifier": "Contact C"},
        ],
        "relationships": [
            {"source": "inc-1", "target": "v-1", "rule_id": "related_incident", "verification_status": "verified", "confidence": 1.0},
            {"source": "v-1", "target": "ph-1", "rule_id": "shared_contact", "verification_status": "verified", "confidence": 0.9},
            {"source": "ph-1", "target": "v-2", "rule_id": "shared_contact", "verification_status": "suspected", "confidence": 0.7},
            # Cycle back to inc-1 (must not infinite loop)
            {"source": "v-2", "target": "inc-1", "rule_id": "related_incident", "verification_status": "suspected", "confidence": 0.5},
        ],
    }

    created = client.post("/api/risk-propagation/simulations", json=payload, headers=headers_a)
    assert created.status_code == 201
    sim_id = created.json()["simulation_id"]
    base_summary = created.json()["result"]["summary"]
    assert base_summary["direct_exposures"] == 1
    assert base_summary["indirect_exposures"] == 2

    # What-if scenario does NOT mutate original incident relationships
    scn = client.post(
        f"/api/risk-propagation/simulations/{sim_id}/scenarios",
        json={
            "name": "Link shared with Contact C",
            "hypothetical_relationships": [
                {"source": "v-1", "target": "v-3", "rule_id": "suspicious_link_shared", "confidence": 0.8}
            ],
        },
        headers=headers_a,
    )
    assert scn.status_code == 201
    assert scn.json()["is_hypothetical"] is True
    assert scn.json()["exposure_delta"] == 1

    # Original graph remains unchanged
    graph = client.get(f"/api/risk-propagation/simulations/{sim_id}/graph", headers=headers_a)
    assert graph.status_code == 200
    assert len(graph.json()["edges"]) == 4

    # Report & Recommendations
    rep = client.get(f"/api/risk-propagation/simulations/{sim_id}/report", headers=headers_a)
    assert rep.status_code == 200
    assert len(rep.json()["scenarios"]) == 1
    assert rep.json()["recommendations"]

    # Isolation
    assert client.get(f"/api/risk-propagation/simulations/{sim_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/risk-propagation/simulations/{sim_id}", headers=headers_b).status_code == 404

    # Delete
    assert client.delete(f"/api/risk-propagation/simulations/{sim_id}", headers=headers_a).status_code == 200
