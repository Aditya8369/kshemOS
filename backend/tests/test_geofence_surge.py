"""Unit tests for geofence surge anomaly detection & nodal station escalation (#963)."""

from __future__ import annotations

import pytest

from app.services.geofence_surge import detect_geofence_surges, get_nodal_route


def test_detect_geofence_surges_flags_spikes_and_routes_deterministically():
    observations = [
        {
            "zone_id": "GEO-FIN-01",
            "zone_name": "Financial Corridor",
            "window_id": "2026-12-28T10:00Z",
            "current_count": 9,
            "baseline_count": 2.0,
            "lat": 28.63,
            "lng": 77.218,
        },
        {
            "zone_id": "GEO-CENTRAL",
            "window_id": "2026-12-28T10:00Z",
            "current_count": 2,
            "baseline_count": 2.0,
        },
        {
            "zone_id": "GEO-UNKNOWN",
            "window_id": "2026-12-28T10:00Z",
            "current_count": 5,
            "baseline_count": 0.0,
        },
    ]

    result = detect_geofence_surges(observations, multiplier=2.0, min_current_count=3)
    assert result["evaluated_zones"] == 3
    assert result["surge_count"] == 2
    assert result["surges"][0]["zone_id"] == "GEO-UNKNOWN"  # 5.0x > 4.5x
    assert result["surges"][0]["escalation_route"]["station_id"] == "NODAL-STATE-HQ"
    assert result["surges"][1]["zone_id"] == "GEO-FIN-01"
    assert result["surges"][1]["priority"] == "critical"
    assert result["surges"][1]["escalation_route"]["station_id"] == "NODAL-DL-FIN"


def test_detect_geofence_surges_deduplicates_and_rejects_invalid_inputs():
    obs = [
        {"zone_id": "GEO-CYBER-HUB", "window_id": "w1", "current_count": 6, "baseline_count": 1},
        {"zone_id": "GEO-CYBER-HUB", "window_id": "w1", "current_count": 6, "baseline_count": 1},
    ]
    res = detect_geofence_surges(obs, multiplier=2.0, min_current_count=3)
    assert res["surge_count"] == 1
    assert res["deduplicated_count"] == 1

    with pytest.raises(ValueError, match="Invalid coordinates"):
        detect_geofence_surges(
            [{"zone_id": "Z1", "current_count": 5, "baseline_count": 1, "lat": 99.0, "lng": 77.0}]
        )

    with pytest.raises(ValueError, match="Both lat and lng"):
        detect_geofence_surges(
            [{"zone_id": "Z1", "current_count": 5, "baseline_count": 1, "lat": 28.0}]
        )

    with pytest.raises(ValueError, match="multiplier"):
        detect_geofence_surges([], multiplier=0.0)

    assert get_nodal_route("geo-restricted")["station_id"] == "NODAL-DL-SEC"
