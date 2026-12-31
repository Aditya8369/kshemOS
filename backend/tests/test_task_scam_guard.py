"""Unit and API tests for task-scam funnel stage detector (#1122)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import task_scam_guard
from app.services.task_funnel_detector import analyze_task_scam_funnel


def test_frozen_withdrawal_triggers_critical_alert_and_transitions():
    res = analyze_task_scam_funnel(
        message_text=(
            "Rate hotel on Google Maps for daily payout, join our Telegram group @hr_desk_bot. "
            "Complete VIP task recharge and deposit now. Account frozen: pay tax to withdraw and unlock funds."
        ),
        already_paid_inr=5000,
        next_deposit_asked_inr=15000,
    )
    assert res["alert_level"] == "critical"
    assert res["risk_score"] >= 85
    assert "stage_4_withdrawal_extortion" in res["detected_stages"]
    assert len(res["stage_transitions"]) >= 2
    assert any(w["stage"] == "stage_4_withdrawal_extortion" for w in res["stage_warnings"])

    standalone_freeze = analyze_task_scam_funnel(message_text="Account frozen, pay penalty fee to unlock funds.")
    assert standalone_freeze["alert_level"] == "critical"
    assert standalone_freeze["risk_score"] >= 85


def test_benign_message_and_empty_input():
    benign = analyze_task_scam_funnel(message_text="Interview scheduled tomorrow at our Pune office.")
    assert benign["alert_level"] == "low"
    assert benign["detected_stages"] == []

    with pytest.raises(ValueError):
        analyze_task_scam_funnel(message_text="")


def test_task_scam_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(task_scam_guard.router)
    client = TestClient(test_app)

    ok = client.post(
        "/api/task-scam/analyze",
        json={"message_text": "Prepaid VIP task on Telegram @bonus_hr. Account frozen, pay tax to withdraw."},
    )
    assert ok.status_code == 200
    assert ok.json()["alert_level"] == "critical"
    assert ok.json()["stage_warnings"]

    bad = client.post("/api/task-scam/analyze", json={"message_text": ""})
    assert bad.status_code == 400
