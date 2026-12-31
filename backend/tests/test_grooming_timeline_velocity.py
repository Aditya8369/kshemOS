import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.routers.grooming_guard import router  # noqa: E402
from app.services.grooming_stages import detect_grooming_progression  # noqa: E402


def _make_client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_detects_ordered_multistage_dated_grooming_progression():
    entries = [
        {
            "event_date": "2026-12-01",
            "sender": "Contact",
            "message": "Sorry wrong number, maybe it is destiny. Let us move to telegram.",
        },
        {
            "event_date": "2026-12-03",
            "sender": "Contact",
            "message": "My uncle taught me crypto arbitrage and guaranteed profit with MT5.",
        },
        {
            "event_date": "2026-12-05",
            "sender": "Contact",
            "message": "Start with small 100 usdt and do a test withdrawal to verify.",
        },
        {
            "event_date": "2026-12-07",
            "sender": "Contact",
            "message": "Your withdrawal frozen, pay tax first as anti-money laundering fee.",
        },
    ]

    result = detect_grooming_progression(
        conversation_entries=entries,
        total_deposited_inr=75000.0,
    )

    assert result["stages_detected_count"] == 4
    assert result["highest_stage_reached"] == "stage_4_frozen_tax_extortion"
    assert result["verdict"] == "active_pig_butchering_grooming"
    assert result["input_was_out_of_order"] is False
    velocity = result["progression_velocity"]
    assert velocity["is_ordered_progression"] is True
    assert velocity["velocity_band"] == "rapid"
    assert velocity["velocity_score"] == 74
    assert [t["relation"] for t in velocity["transitions"]] == [
        "forward_progression",
        "forward_progression",
        "forward_progression",
    ]
    assert len(result["interventions"]) == 4
    assert result["interventions"][-1]["priority"] == "critical"
    assert "do not constitute definitive proof" in result["assessment_note"]


def test_sorts_out_of_order_dated_events_deterministically():
    entries = [
        {
            "event_date": "2026-12-10",
            "sender": "Contact",
            "message": "Add more capital to join the vip pool after test withdrawal.",
        },
        {
            "event_date": "2026-12-01",
            "sender": "Contact",
            "message": "Let us switch to telegram so we can chat privately.",
        },
    ]

    result = detect_grooming_progression(conversation_entries=entries)

    assert result["input_was_out_of_order"] is True
    assert result["timeline"][0]["day"] == 1
    assert result["timeline"][1]["day"] == 10
    assert result["progression_velocity"]["transitions"][0]["relation"] == "skipped_stage"
    assert result["progression_velocity"]["velocity_band"] == "accelerated"


def test_benign_single_stage_or_clean_timeline_stays_low_risk():
    benign = detect_grooming_progression(
        conversation_entries=[
            {"event_date": "2026-12-01", "sender": "Friend", "message": "Coffee tomorrow at 5pm?"},
            {"event_date": "2026-12-02", "sender": "Friend", "message": "Let us meet near the metro."},
        ]
    )

    assert benign["stages_detected_count"] == 0
    assert benign["verdict"] == "low_grooming_risk"
    assert benign["progression_velocity"]["velocity_band"] == "none"
    assert benign["progression_velocity"]["velocity_score"] == 0
    assert benign["interventions"][0]["priority"] == "info"


def test_invalid_date_and_empty_input_rejected_via_api():
    client = _make_client()

    bad_date = client.post(
        "/api/grooming/timeline/velocity",
        json={
            "conversation_entries": [
                {"event_date": "not-a-date", "sender": "Contact", "message": "hello there"}
            ]
        },
    )
    assert bad_date.status_code == 400
    assert "Invalid event_date" in bad_date.json()["detail"]

    empty_resp = client.post("/api/grooming/timeline/velocity", json={})
    assert empty_resp.status_code == 400

    valid_resp = client.post(
        "/api/grooming/timeline/velocity",
        json={
            "conversation_entries": [
                {"event_date": "2026-12-01", "sender": "Contact", "message": "Move to whatsapp, destiny."},
                {"event_date": "2026-12-02", "sender": "Contact", "message": "Guaranteed profit with defi node."},
            ]
        },
    )
    assert valid_resp.status_code == 200
    body = valid_resp.json()
    assert body["stages_detected_count"] == 2
    assert body["progression_velocity"]["is_ordered_progression"] is True
