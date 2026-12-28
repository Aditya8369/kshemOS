"""Capacity-aware mutual-aid nodal station fallback matrix and SLA breach escalation engine."""

from __future__ import annotations

import threading
import time
from typing import Any

_lock = threading.RLock()
_escalation_audit_log: list[dict[str, Any]] = []

DEFAULT_NODAL_STATIONS: list[dict[str, Any]] = [
    {
        "station_id": "SA-CENTRAL-01",
        "agency": "Delhi Cyber Metro",
        "region": "Central Zone",
        "tier": 1,
        "capacity": 30,
        "active_load": 30,
        "proximity_rank": 1,
        "coordinator": "DCP Central Cyber",
    },
    {
        "station_id": "SA-SOUTH-01",
        "agency": "NCR South Cyber Cell",
        "region": "South Zone",
        "tier": 1,
        "capacity": 28,
        "active_load": 14,
        "proximity_rank": 2,
        "coordinator": "ACP South Zone",
    },
    {
        "station_id": "SA-EAST-01",
        "agency": "East Metro Rapid Desk",
        "region": "East Zone",
        "tier": 2,
        "capacity": 25,
        "active_load": 10,
        "proximity_rank": 3,
        "coordinator": "PI East Nodal",
    },
    {
        "station_id": "SA-WEST-01",
        "agency": "West Corridor Nodal Unit",
        "region": "West Zone",
        "tier": 2,
        "capacity": 20,
        "active_load": 18,
        "proximity_rank": 4,
        "coordinator": "PI West Nodal",
    },
    {
        "station_id": "SA-STATE-HQ",
        "agency": "State Cyber Crime HQ",
        "region": "State Command",
        "tier": 3,
        "capacity": 50,
        "active_load": 12,
        "proximity_rank": 5,
        "coordinator": "IGP Cyber Coordinator",
    },
]


def rank_fallback_stations(
    primary_station_id: str,
    *,
    stations: list[dict[str, Any]] | None = None,
    required_capacity: int = 1,
) -> list[dict[str, Any]]:
    """Deterministically rank eligible backup nodal stations by remaining capacity and proximity."""
    if required_capacity < 1:
        raise ValueError("required_capacity must be >= 1")

    primary_key = (primary_station_id or "").strip().upper()
    if not primary_key:
        raise ValueError("primary_station_id is required")

    pool = stations if stations is not None else DEFAULT_NODAL_STATIONS
    eligible: list[dict[str, Any]] = []

    for station in pool:
        sid = str(station.get("station_id") or "").strip().upper()
        if not sid or sid == primary_key:
            continue
        capacity = int(station.get("capacity", 0))
        active_load = int(station.get("active_load", 0))
        if capacity < 0 or active_load < 0:
            raise ValueError(f"Invalid capacity/load for station '{sid}'")
        remaining = capacity - active_load
        if remaining < required_capacity:
            continue
        utilization = round(active_load / capacity, 4) if capacity > 0 else 1.0
        proximity = int(station.get("proximity_rank", 999))
        eligible.append(
            {
                "station_id": sid,
                "agency": str(station.get("agency") or sid),
                "region": str(station.get("region") or "Unknown"),
                "tier": int(station.get("tier", 2)),
                "capacity": capacity,
                "active_load": active_load,
                "remaining_capacity": remaining,
                "utilization_ratio": utilization,
                "proximity_rank": proximity,
                "coordinator": str(station.get("coordinator") or "Regional Coordinator"),
                "reason_code": "CAPACITY_AND_PROXIMITY_MATCH",
            }
        )

    eligible.sort(key=lambda s: (-s["remaining_capacity"], s["proximity_rank"], s["station_id"]))
    return eligible


def evaluate_sla_escalations(
    requests: list[dict[str, Any]],
    *,
    now_ms: int | None = None,
    stations: list[dict[str, Any]] | None = None,
    seen_escalation_keys: set[str] | None = None,
) -> dict[str, Any]:
    """Escalate unacknowledged mutual-aid requests past their SLA deadline to ranked fallbacks."""
    current_ms = int(time.time() * 1000) if now_ms is None else int(now_ms)
    seen = set(seen_escalation_keys) if seen_escalation_keys is not None else set()
    escalations: list[dict[str, Any]] = []
    deduplicated_count = 0

    for req in requests:
        request_id = str(req.get("request_id") or "").strip()
        if not request_id:
            raise ValueError("request_id is required for every mutual-aid request")

        status = str(req.get("status") or "pending").strip().lower()
        if status in {"acknowledged", "resolved", "cancelled", "deescalated"}:
            continue

        deadline_raw = req.get("sla_deadline_ms")
        if deadline_raw is None:
            continue
        deadline_ms = int(deadline_raw)
        if current_ms <= deadline_ms:
            continue

        primary_station = str(req.get("primary_station_id") or "").strip().upper()
        if not primary_station:
            raise ValueError(f"primary_station_id is required for request '{request_id}'")

        current_tier = int(req.get("escalation_tier", 1))
        next_tier = current_tier + 1
        dedup_key = f"{request_id}:tier-{next_tier}"
        if dedup_key in seen:
            deduplicated_count += 1
            continue
        seen.add(dedup_key)

        required_capacity = max(1, int(req.get("requested_units_count", 1)))
        ranked = rank_fallback_stations(
            primary_station,
            stations=stations,
            required_capacity=required_capacity,
        )

        overdue_ms = current_ms - deadline_ms
        if ranked:
            chosen = ranked[0]
            event = {
                "request_id": request_id,
                "from_station_id": primary_station,
                "to_station_id": chosen["station_id"],
                "target_agency": chosen["agency"],
                "coordinator": chosen["coordinator"],
                "escalation_tier": next_tier,
                "overdue_ms": overdue_ms,
                "status": "escalated",
                "reason_code": "SLA_BREACH_FALLBACK_ASSIGNED",
                "remaining_capacity": chosen["remaining_capacity"],
                "fallback_candidates_considered": len(ranked),
                "dedup_key": dedup_key,
                "timestamp_ms": current_ms,
            }
        else:
            event = {
                "request_id": request_id,
                "from_station_id": primary_station,
                "to_station_id": None,
                "target_agency": "REGIONAL_COORDINATOR",
                "coordinator": "Duty Regional Coordinator",
                "escalation_tier": next_tier,
                "overdue_ms": overdue_ms,
                "status": "no_eligible_fallback",
                "reason_code": "NO_FALLBACK_CAPACITY",
                "remaining_capacity": 0,
                "fallback_candidates_considered": 0,
                "dedup_key": dedup_key,
                "timestamp_ms": current_ms,
            }

        escalations.append(event)
        with _lock:
            _escalation_audit_log.append(dict(event))

    escalations.sort(key=lambda e: (-e["overdue_ms"], e["request_id"]))
    return {
        "evaluated_at_ms": current_ms,
        "evaluated_count": len(requests),
        "escalated_count": len(escalations),
        "deduplicated_count": deduplicated_count,
        "escalations": escalations,
    }


def get_escalation_audit_log() -> list[dict[str, Any]]:
    with _lock:
        return [dict(entry) for entry in _escalation_audit_log]


def reset_escalation_audit_log() -> None:
    with _lock:
        _escalation_audit_log.clear()
