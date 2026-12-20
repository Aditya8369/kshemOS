"""API router for SIM-swap and telecom tower anomaly correlation."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.sim_swap_detector import TowerEvent, analyze_telecom_events

router = APIRouter(prefix="/api/telecom-correlator", tags=["telecom-correlator"])


class TowerEventIn(BaseModel):
    timestamp: str
    cell_id: str
    lat: float
    lon: float
    imsi_suffix: str
    carrier: str


class TelecomAnalyzeRequest(BaseModel):
    phone_number: str = Field(..., min_length=5)
    is_voip_cli: bool = False
    events: list[TowerEventIn] = Field(default_factory=list)


@router.post("/analyze")
def analyze_telecom(payload: TelecomAnalyzeRequest) -> dict:
    """Correlate SIM-swap, impossible-travel tower hops, and VoIP CLI signals."""
    events = [TowerEvent(**ev.model_dump()) for ev in payload.events]
    return analyze_telecom_events(
        phone_number=payload.phone_number,
        events=events,
        is_voip_cli=payload.is_voip_cli,
    )
