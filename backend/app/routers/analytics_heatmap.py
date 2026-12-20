from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.services.surge_detector import (
    compute_regional_heatmap,
    ingest_telemetry_event,
)

router = APIRouter(prefix="/api/analytics", tags=["Regional Scam Heatmap"])


class TelemetryEventRequest(BaseModel):
    region: str = Field(..., min_length=2, max_length=64)
    typology: str = Field(default="digital_arrest", max_length=48)
    loss_inr: float = Field(default=50000.0, ge=0.0)


@router.get("/heatmap")
def get_regional_heatmap(window_hours: int = Query(default=6, ge=1, le=48)):
    return compute_regional_heatmap(window_hours=window_hours)


@router.post("/telemetry")
def record_incident_telemetry(body: TelemetryEventRequest):
    event = ingest_telemetry_event(
        region=body.region,
        typology=body.typology,
        loss_inr=body.loss_inr,
    )
    return {"recorded": True, "event": event}