"""Unit tests for SIM-swap & telecom tower anomaly correlator."""

from app.services.sim_swap_detector import TowerEvent, analyze_telecom_events


def test_sim_swap_and_impossible_travel_detected():
    events = [
        TowerEvent("2026-12-03T10:00:00Z", "CELL-DEL-1", 28.6139, 77.2090, "1111", "Airtel"),
        TowerEvent("2026-12-03T10:15:00Z", "CELL-BOM-9", 19.0760, 72.8777, "9999", "Jio"),
    ]
    res = analyze_telecom_events("+919876543210", events)
    assert res["verdict"] == "critical"
    assert res["risk_score"] >= 70
    types = {a["type"] for a in res["anomalies"]}
    assert "sim_swap_imsi_change" in types
    assert "impossible_travel_tower_hop" in types


def test_normal_telecom_events():
    events = [
        TowerEvent("2026-12-03T10:00:00Z", "CELL-1", 28.6139, 77.2090, "1111", "Airtel"),
        TowerEvent("2026-12-03T11:00:00Z", "CELL-2", 28.6200, 77.2150, "1111", "Airtel"),
    ]
    res = analyze_telecom_events("+919876543210", events)
    assert res["verdict"] == "normal"
    assert res["risk_score"] == 0
