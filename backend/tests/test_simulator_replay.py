"""Unit and API tests for scam simulation replay & risk attribution timeline (#965)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import simulator
from app.services.simulator_replay import replay_scenario_turns


def test_builtin_scenario_replay_is_deterministic_and_marks_intervention():
    r1 = replay_scenario_turns("cbi_customs_parcel", intervention_threshold=50)
    r2 = replay_scenario_turns("cbi_customs_parcel", intervention_threshold=50)
    assert r1 == r2
    assert r1["total_turns"] >= 2
    assert r1["timeline"][0]["turn_index"] == 0
    assert r1["intervention_turn_index"] is not None
    idx = r1["intervention_turn_index"]
    assert r1["timeline"][idx]["intervention_triggered"] is True
    assert r1["timeline"][idx]["risk_score"] >= 50
    assert sum(t["risk_delta"] for t in r1["timeline"]) == r1["final_risk_score"]


def test_replay_edge_cases_unknown_empty_and_invalid_threshold():
    with pytest.raises(KeyError):
        replay_scenario_turns("does_not_exist")

    with pytest.raises(ValueError):
        replay_scenario_turns("cbi_customs_parcel", intervention_threshold=0)

    empty = replay_scenario_turns("custom", custom_turns=[])
    assert empty["total_turns"] == 0
    assert empty["final_risk_score"] == 0
    assert empty["intervention_turn_index"] is None
    assert empty["timeline"] == []


def test_simulator_replay_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(simulator.router)
    client = TestClient(test_app)

    ok = client.get("/api/simulator/scenarios/cbi_customs_parcel/replay?intervention_threshold=50")
    assert ok.status_code == 200
    assert ok.json()["total_turns"] >= 2

    missing = client.get("/api/simulator/scenarios/nope/replay")
    assert missing.status_code == 404

    custom = client.post(
        "/api/simulator/scenarios/custom/replay",
        json={
            "intervention_threshold": 40,
            "custom_turns": [
                "Hello, calling from Mumbai customs about your seized parcel.",
                "You are under digital arrest. Transfer Rs 50,000 via RTGS to RBI escrow now.",
            ],
        },
    )
    assert custom.status_code == 200
    assert len(custom.json()["timeline"]) == 2
