"""Geofence surge anomaly detection and deterministic nodal station escalation routing."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

NODAL_STATION_ROUTES: dict[str, dict[str, str]] = {
    "GEO-CENTRAL": {
        "station_id": "NODAL-DL-CENTRAL",
        "station_name": "Central Cyber Crime Nodal Station",
        "assigned_officer": "ACP R. Verma",
        "contact_channel": "central-nodal@kshemos.gov.in",
    },
    "GEO-FIN-01": {
        "station_id": "NODAL-DL-FIN",
        "station_name": "Financial Corridor Cyber Cell",
        "assigned_officer": "PI S. Deshmukh",
        "contact_channel": "fin-nodal@kshemos.gov.in",
    },
    "GEO-RESTRICTED": {
        "station_id": "NODAL-DL-SEC",
        "station_name": "Diplomatic Enclave Quick Response Desk",
        "assigned_officer": "DCP A. Nair",
        "contact_channel": "sec-nodal@kshemos.gov.in",
    },
    "GEO-CYBER-HUB": {
        "station_id": "NODAL-DL-CYBER",
        "station_name": "Cyber Hub Rapid Triage Unit",
        "assigned_officer": "Inspector K. Rao",
        "contact_channel": "cyberhub-nodal@kshemos.gov.in",
    },
}

DEFAULT_NODAL_ROUTE: dict[str, str] = {
    "station_id": "NODAL-STATE-HQ",
    "station_name": "State Cyber Crime Nodal HQ",
    "assigned_officer": "Duty Nodal Officer",
    "contact_channel": "hq-nodal@kshemos.gov.in",
}


def get_nodal_route(zone_id: str) -> dict[str, str]:
    """Deterministically resolve the designated nodal station for a geofence zone."""
    key = (zone_id or "").strip().upper()
    return dict(NODAL_STATION_ROUTES.get(key, DEFAULT_NODAL_ROUTE))


def _validate_coordinates(lat: Any, lng: Any) -> None:
    if lat is None and lng is None:
        return
    if lat is None or lng is None:
        raise ValueError("Both lat and lng must be provided together")
    lat_f = float(lat)
    lng_f = float(lng)
    if not (-90.0 <= lat_f <= 90.0) or not (-180.0 <= lng_f <= 180.0):
        raise ValueError(f"Invalid coordinates: lat={lat_f}, lng={lng_f}")


def detect_geofence_surges(
    observations: list[dict[str, Any]],
    *,
    multiplier: float = 2.0,
    min_current_count: int = 3,
    seen_event_keys: set[str] | None = None,
) -> dict[str, Any]:
    """Detect statistical incident surges against rolling baselines and assign nodal escalations."""
    if multiplier <= 0:
        raise ValueError("multiplier must be > 0")
    if min_current_count < 1:
        raise ValueError("min_current_count must be >= 1")

    active_seen = set(seen_event_keys) if seen_event_keys is not None else set()
    surges: list[dict[str, Any]] = []
    deduplicated_count = 0
    evaluated_at = datetime.now(timezone.utc).isoformat()

    for obs in observations:
        zone_id = str(obs.get("zone_id") or "").strip().upper()
        if not zone_id:
            raise ValueError("zone_id is required for every observation")

        _validate_coordinates(obs.get("lat"), obs.get("lng"))

        current_count = int(obs.get("current_count", 0))
        baseline_count = float(obs.get("baseline_count", 0.0))
        if current_count < 0 or baseline_count < 0:
            raise ValueError("current_count and baseline_count must be >= 0")

        window_id = str(obs.get("window_id") or "default").strip()
        dedup_key = f"{zone_id}:{window_id}"

        effective_baseline = max(baseline_count, 1.0)
        spike_ratio = round(current_count / effective_baseline, 2)
        is_surge = (
            current_count >= min_current_count
            and current_count >= effective_baseline * multiplier
        )

        if not is_surge:
            continue

        if dedup_key in active_seen:
            deduplicated_count += 1
            continue
        active_seen.add(dedup_key)

        if spike_ratio >= 3.0:
            priority = "critical"
        elif spike_ratio >= 2.0:
            priority = "high"
        else:
            priority = "medium"

        route = get_nodal_route(zone_id)
        surges.append(
            {
                "zone_id": zone_id,
                "zone_name": str(obs.get("zone_name") or zone_id),
                "window_id": window_id,
                "current_count": current_count,
                "baseline_count": round(baseline_count, 2),
                "spike_ratio": spike_ratio,
                "priority": priority,
                "escalation_route": route,
                "dedup_key": dedup_key,
            }
        )

    surges.sort(key=lambda s: (-s["spike_ratio"], s["zone_id"]))
    return {
        "evaluated_at": evaluated_at,
        "evaluated_zones": len(observations),
        "multiplier": multiplier,
        "min_current_count": min_current_count,
        "surge_count": len(surges),
        "deduplicated_count": deduplicated_count,
        "surges": surges,
    }
