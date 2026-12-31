from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.models import (
    GeofenceAlert,
    GeofenceBoundary,
    GeofenceRule,
    LocationPingRequest,
    LocationPingResponse,
)
from app.services import geofence
from app.services.geofence_surge import NODAL_STATION_ROUTES, detect_geofence_surges

router = APIRouter(prefix="/api/geofence", tags=["Geofencing & Tactical Map"])


class SurgeObservationInput(BaseModel):
    zone_id: str = Field(..., min_length=1)
    zone_name: Optional[str] = None
    window_id: str = Field(default="current")
    current_count: int = Field(..., ge=0)
    baseline_count: float = Field(..., ge=0.0)
    lat: Optional[float] = None
    lng: Optional[float] = None


class SurgeEvaluateRequest(BaseModel):
    observations: list[SurgeObservationInput] = Field(default_factory=list)
    multiplier: float = Field(default=2.0, gt=0.0)
    min_current_count: int = Field(default=3, ge=1)


# ---------- Boundaries ----------

@router.get("/boundaries", response_model=list[GeofenceBoundary])
def list_boundaries():
    return geofence.get_all_boundaries()


@router.post("/boundaries", response_model=GeofenceBoundary, status_code=201)
def create_boundary(payload: GeofenceBoundary):
    return geofence.create_boundary(payload.model_dump())


@router.put("/boundaries/{boundary_id}", response_model=GeofenceBoundary)
def update_boundary(boundary_id: str, payload: dict):
    updated = geofence.update_boundary(boundary_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Boundary not found")
    return updated


@router.delete("/boundaries/{boundary_id}", status_code=204)
def delete_boundary(boundary_id: str):
    if not geofence.delete_boundary(boundary_id):
        raise HTTPException(status_code=404, detail="Boundary not found")
    return None


# ---------- Rules ----------

@router.get("/rules", response_model=list[GeofenceRule])
def list_rules():
    return geofence.get_all_rules()


@router.post("/rules", response_model=GeofenceRule, status_code=201)
def create_rule(payload: GeofenceRule):
    return geofence.create_rule(payload.model_dump())


@router.put("/rules/{rule_id}", response_model=GeofenceRule)
def update_rule(rule_id: str, payload: dict):
    updated = geofence.update_rule(rule_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule not found")
    return updated


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str):
    if not geofence.delete_rule(rule_id):
        raise HTTPException(status_code=404, detail="Rule not found")
    return None


# ---------- Alerts ----------

@router.get("/alerts", response_model=list[GeofenceAlert])
def list_alerts(
    severity: Optional[str] = None,
    event_type: Optional[str] = None,
    acknowledged: Optional[bool] = None,
):
    sev = severity if isinstance(severity, str) else None
    evt = event_type if isinstance(event_type, str) else None
    ack = acknowledged if isinstance(acknowledged, bool) else None
    return geofence.get_alerts(
        severity=sev,
        event_type=evt,
        acknowledged=ack,
    )


@router.post("/alerts/{alert_id}/acknowledge", response_model=dict)
def acknowledge_alert(alert_id: str):
    if not geofence.acknowledge_alert(alert_id):
        raise HTTPException(status_code=404, detail="Alert not found")
    return {"id": alert_id, "acknowledged": True}


@router.delete("/alerts", response_model=dict)
def clear_alerts():
    count = geofence.clear_alerts()
    return {"cleared_count": count}


# ---------- Telemetry / Location Ping ----------

@router.post("/ping", response_model=LocationPingResponse)
def location_ping(payload: LocationPingRequest):
    """Update location for a tracked field unit and evaluate geofence events."""
    return geofence.process_location_ping(
        entity_id=payload.entity_id,
        team=payload.team,
        lat=payload.lat,
        lng=payload.lng,
        timestamp=payload.timestamp,
    )


@router.get("/nodal-routes")
def list_nodal_station_routes():
    """Return deterministic geofence-zone to nodal-station escalation routing table."""
    return {"routes": NODAL_STATION_ROUTES}


@router.post("/surges/evaluate")
def evaluate_geofence_surges(payload: SurgeEvaluateRequest):
    """Detect incident surges against rolling baselines and assign nodal station escalations."""
    try:
        return detect_geofence_surges(
            [o.model_dump() for o in payload.observations],
            multiplier=payload.multiplier,
            min_current_count=payload.min_current_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
