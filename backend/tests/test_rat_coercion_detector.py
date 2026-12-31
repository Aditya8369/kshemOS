"""Unit and API tests for unified RAT & screen-share coercion detector (#1121)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import rat_shield, remote_guard
from app.services.rat_coercion_detector import evaluate_unified_rat_coercion


def test_active_rat_with_banking_triggers_critical_kill_switch():
    res = evaluate_unified_rat_coercion(
        transcript="Please install AnyDesk and read the 9-digit code while opening your banking app.",
        detected_packages=["com.anydesk.anydeskandroid"],
        screen_share_active=True,
        banking_session_active=True,
        active_phone_call=True,
    )
    assert res["severity"] == "critical"
    assert res["intervention"] == "kill_switch_disconnect"
    assert "anydesk" in res["matched_rat_tools"]
    assert "active_banking_with_remote_access" in res["reasons"]


def test_legitimate_rat_presence_alone_is_low_risk():
    res = evaluate_unified_rat_coercion(
        detected_packages=["TeamViewer"],
        screen_share_active=False,
        banking_session_active=False,
    )
    assert res["severity"] == "low"
    assert res["intervention"] == "informational_only"


def test_unified_endpoints_on_both_routers():
    test_app = FastAPI()
    test_app.include_router(rat_shield.router)
    test_app.include_router(remote_guard.router)
    client = TestClient(test_app)

    payload = {
        "active_url": "https://netbanking.hdfcbank.com",
        "detected_packages": ["quicksupport"],
        "screen_share_active": True,
    }
    r1 = client.post("/api/rat-shield/evaluate-unified", json=payload)
    r2 = client.post("/api/remote-guard/evaluate-unified", json=payload)
    assert r1.status_code == 200 and r1.json()["severity"] == "critical"
    assert r2.status_code == 200 and r2.json()["severity"] == "critical"
