import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.spatial_kde_patrol import estimate_hotspot_kde_and_patrol  # noqa: E402


def test_clustered_recent_incidents_rank_above_stale_dispersed():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    recent_ts = (now - timedelta(hours=1)).isoformat()
    stale_ts = (now - timedelta(hours=96)).isoformat()

    incidents = [
        {"id": "c1", "lat": 28.6139, "lng": 77.2090, "timestamp": recent_ts},
        {"id": "c2", "lat": 28.6145, "lng": 77.2095, "timestamp": recent_ts},
        {"id": "c3", "lat": 28.6150, "lng": 77.2100, "timestamp": recent_ts},
        {"id": "s1", "lat": 19.0760, "lng": 72.8777, "timestamp": stale_ts},
        {"id": "s2", "lat": 13.0827, "lng": 80.2707, "timestamp": stale_ts},
    ]

    result = estimate_hotspot_kde_and_patrol(
        incidents,
        bandwidth_km=2.0,
        half_life_hours=24.0,
        top_n=3,
        available_units=4,
        reference_time=now,
    )

    assert result["valid_incidents"] == 5
    sectors = result["patrol_sectors"]
    assert len(sectors) >= 2
    assert sectors[0]["rank"] == 1
    assert abs(sectors[0]["center_lat"] - 28.61) < 0.03
    assert sectors[0]["density_score"] > sectors[1]["density_score"]
    assert sectors[0]["recommended_units"] >= 1


def test_handles_empty_invalid_coords_and_duplicates():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    empty = estimate_hotspot_kde_and_patrol([], reference_time=now)
    assert empty["patrol_sectors"] == []
    assert empty["valid_incidents"] == 0

    mixed = estimate_hotspot_kde_and_patrol(
        [
            {"id": "dup", "lat": 28.6, "lng": 77.2, "timestamp": now.isoformat()},
            {"id": "dup", "lat": 28.6, "lng": 77.2, "timestamp": now.isoformat()},
            {"id": "bad1", "lat": 999.0, "lng": 77.2},
            {"id": "bad2", "lat": None, "lng": 77.2},
        ],
        reference_time=now,
    )
    assert mixed["valid_incidents"] == 1
    assert mixed["duplicates_ignored"] == 1
    assert mixed["skipped_invalid"] == 2

    with pytest.raises(ValueError):
        estimate_hotspot_kde_and_patrol([], cell_size_deg=0.0)
