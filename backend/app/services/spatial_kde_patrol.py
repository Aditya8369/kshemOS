"""Deterministic grid-based Kernel Density Estimation (KDE) and patrol sector ranking.

Computes time-decayed incident density scores across spatial grid cells using a
Gaussian kernel over great-circle (Haversine) distance in kilometers.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

EARTH_RADIUS_KM = 6371.0
MAX_GRID_CELLS = 500


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    rlat1, rlng1 = math.radians(lat1), math.radians(lng1)
    rlat2, rlng2 = math.radians(lat2), math.radians(lng2)
    dlat = rlat2 - rlat1
    dlng = rlng2 - rlng1
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlng / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def _parse_timestamp(raw: Any, fallback: datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if isinstance(raw, str) and raw.strip():
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return fallback
    return fallback


def _valid_coord(lat: Any, lng: Any) -> tuple[float, float] | None:
    try:
        flat = float(lat)
        flng = float(lng)
    except (TypeError, ValueError):
        return None
    if math.isnan(flat) or math.isnan(flng) or math.isinf(flat) or math.isinf(flng):
        return None
    if not (-90.0 <= flat <= 90.0 and -180.0 <= flng <= 180.0):
        return None
    return flat, flng


def estimate_hotspot_kde_and_patrol(
    incidents: list[dict[str, Any]],
    *,
    cell_size_deg: float = 0.02,
    bandwidth_km: float = 3.0,
    half_life_hours: float = 24.0,
    top_n: int = 5,
    available_units: int = 6,
    reference_time: datetime | None = None,
) -> dict[str, Any]:
    """Compute time-decayed KDE scores per grid cell and rank patrol sectors."""
    if cell_size_deg <= 0 or cell_size_deg > 5.0:
        raise ValueError("cell_size_deg must be in (0, 5.0].")
    if bandwidth_km <= 0 or bandwidth_km > 100.0:
        raise ValueError("bandwidth_km must be in (0, 100.0].")
    if half_life_hours <= 0:
        raise ValueError("half_life_hours must be positive.")
    if top_n < 1 or top_n > 50:
        raise ValueError("top_n must be between 1 and 50.")
    if available_units < 0:
        raise ValueError("available_units cannot be negative.")

    ref_dt = reference_time or datetime.now(timezone.utc)
    if ref_dt.tzinfo is None:
        ref_dt = ref_dt.replace(tzinfo=timezone.utc)

    seen_ids: set[str] = set()
    valid_points: list[dict[str, Any]] = []
    skipped_invalid = 0
    duplicates_ignored = 0

    for item in incidents or []:
        if not isinstance(item, dict):
            skipped_invalid += 1
            continue
        inc_id = str(item.get("id") or "").strip()
        if inc_id:
            if inc_id in seen_ids:
                duplicates_ignored += 1
                continue
            seen_ids.add(inc_id)

        coord = _valid_coord(item.get("lat"), item.get("lng"))
        if coord is None:
            skipped_invalid += 1
            continue

        lat, lng = coord
        ts = _parse_timestamp(item.get("timestamp"), ref_dt)
        age_hours = max(0.0, (ref_dt - ts).total_seconds() / 3600.0)
        severity_weight = max(0.1, float(item.get("severity_weight", 1.0) or 1.0))
        time_decay = math.exp(-math.log(2.0) * age_hours / half_life_hours)
        valid_points.append(
            {
                "lat": lat,
                "lng": lng,
                "weight": severity_weight * time_decay,
                "age_hours": age_hours,
            }
        )

    if not valid_points:
        return {
            "total_input": len(incidents or []),
            "valid_incidents": 0,
            "skipped_invalid": skipped_invalid,
            "duplicates_ignored": duplicates_ignored,
            "grid_cells_evaluated": 0,
            "patrol_sectors": [],
        }

    # Build bounded candidate grid cells centered on populated buckets.
    cell_buckets: dict[tuple[int, int], int] = {}
    for pt in valid_points:
        cy = math.floor(pt["lat"] / cell_size_deg)
        cx = math.floor(pt["lng"] / cell_size_deg)
        cell_buckets[(cy, cx)] = cell_buckets.get((cy, cx), 0) + 1

    sorted_buckets = sorted(cell_buckets.keys())[:MAX_GRID_CELLS]
    inv_two_bw_sq = 1.0 / (2.0 * bandwidth_km * bandwidth_km)

    scored_cells: list[dict[str, Any]] = []
    for cy, cx in sorted_buckets:
        center_lat = round((cy + 0.5) * cell_size_deg, 6)
        center_lng = round((cx + 0.5) * cell_size_deg, 6)
        density = 0.0
        for pt in valid_points:
            dist = _haversine_km(center_lat, center_lng, pt["lat"], pt["lng"])
            if dist <= bandwidth_km * 4.0:
                density += pt["weight"] * math.exp(-(dist * dist) * inv_two_bw_sq)

        cell_id = f"grid_{cy}_{cx}"
        scored_cells.append(
            {
                "cell_id": cell_id,
                "center_lat": center_lat,
                "center_lng": center_lng,
                "local_incident_count": cell_buckets[(cy, cx)],
                "density_score": round(density, 4),
            }
        )

    scored_cells.sort(key=lambda c: (-c["density_score"], c["cell_id"]))
    top_cells = scored_cells[:top_n]
    total_top_density = sum(c["density_score"] for c in top_cells) or 1.0

    allocated_units = 0
    patrol_sectors: list[dict[str, Any]] = []
    for rank, cell in enumerate(top_cells, start=1):
        share = cell["density_score"] / total_top_density
        if available_units > 0:
            units = max(1, int(round(share * available_units))) if allocated_units < available_units else 0
            units = min(units, available_units - allocated_units)
            allocated_units += units
        else:
            units = 0

        if cell["density_score"] >= 2.0:
            tier = "critical"
        elif cell["density_score"] >= 0.8:
            tier = "high"
        else:
            tier = "elevated"

        patrol_sectors.append(
            {
                "rank": rank,
                **cell,
                "priority_tier": tier,
                "recommended_units": units,
            }
        )

    return {
        "total_input": len(incidents or []),
        "valid_incidents": len(valid_points),
        "skipped_invalid": skipped_invalid,
        "duplicates_ignored": duplicates_ignored,
        "grid_cells_evaluated": len(scored_cells),
        "patrol_sectors": patrol_sectors,
    }
