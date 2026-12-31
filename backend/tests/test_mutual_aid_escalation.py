"""Unit and API tests for mutual-aid SLA escalation & nodal fallback matrix (#1012)."""

from __future__ import annotations

import pytest

from app.services.mutual_aid_escalation import (
    evaluate_sla_escalations,
    get_escalation_audit_log,
    rank_fallback_stations,
    reset_escalation_audit_log,
)


def test_rank_fallback_stations_is_deterministic_and_filters_saturated():
    stations = [
        {"station_id": "S-PRIMARY", "capacity": 10, "active_load": 10, "proximity_rank": 1},
        {"station_id": "S-FULL", "capacity": 10, "active_load": 10, "proximity_rank": 2},
        {"station_id": "S-B", "capacity": 20, "active_load": 10, "proximity_rank": 3},
        {"station_id": "S-A", "capacity": 20, "active_load": 10, "proximity_rank": 3},
        {"station_id": "S-BIG", "capacity": 30, "active_load": 5, "proximity_rank": 4},
    ]
    ranked = rank_fallback_stations("S-PRIMARY", stations=stations, required_capacity=2)
    assert [s["station_id"] for s in ranked] == ["S-BIG", "S-A", "S-B"]

    with pytest.raises(ValueError):
        rank_fallback_stations("", stations=stations)
    with pytest.raises(ValueError):
        rank_fallback_stations("S-PRIMARY", stations=stations, required_capacity=0)


def test_sla_escalation_boundaries_dedup_and_no_fallback():
    reset_escalation_audit_log()
    now_ms = 1_000_000
    requests = [
        {"request_id": "REQ-1", "primary_station_id": "SA-CENTRAL-01", "status": "pending", "sla_deadline_ms": 999_000, "requested_units_count": 2},
        {"request_id": "REQ-BOUNDARY", "primary_station_id": "SA-CENTRAL-01", "status": "pending", "sla_deadline_ms": now_ms},
        {"request_id": "REQ-ACK", "primary_station_id": "SA-CENTRAL-01", "status": "acknowledged", "sla_deadline_ms": 500_000},
        # Duplicate of REQ-1 should be deduplicated
        {"request_id": "REQ-1", "primary_station_id": "SA-CENTRAL-01", "status": "pending", "sla_deadline_ms": 999_000},
    ]
    res = evaluate_sla_escalations(requests, now_ms=now_ms)
    assert res["escalated_count"] == 1
    assert res["deduplicated_count"] == 1
    assert res["escalations"][0]["reason_code"] == "SLA_BREACH_FALLBACK_ASSIGNED"
    assert res["escalations"][0]["to_station_id"] == "SA-STATE-HQ"
    assert len(get_escalation_audit_log()) == 1

    # No eligible fallback
    saturated = [{"station_id": "SA-CENTRAL-01", "capacity": 10, "active_load": 10, "proximity_rank": 1}]
    no_fb = evaluate_sla_escalations(
        [{"request_id": "REQ-NO-FB", "primary_station_id": "SA-CENTRAL-01", "sla_deadline_ms": 900_000}],
        now_ms=now_ms,
        stations=saturated,
    )
    assert no_fb["escalations"][0]["status"] == "no_eligible_fallback"
    assert no_fb["escalations"][0]["reason_code"] == "NO_FALLBACK_CAPACITY"
