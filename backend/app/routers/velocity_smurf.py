"""API router for UPI & IFSC velocity anomaly and mule-split detection."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.velocity_smurf_detector import analyze_velocity_splits

router = APIRouter(prefix="/api/velocity-smurf", tags=["velocity-smurf"])


class TransferItem(BaseModel):
    timestamp: str
    dest_account: str = Field(..., min_length=1)
    dest_ifsc: str = Field(..., min_length=4)
    amount_inr: float = Field(..., gt=0)


class VelocityAnalyzeRequest(BaseModel):
    source_account: str = Field(..., min_length=1)
    window_seconds: int = Field(default=900, ge=60)
    transfers: list[TransferItem] = Field(default_factory=list)


@router.post("/analyze")
def analyze_velocity(payload: VelocityAnalyzeRequest) -> dict:
    """Detect rapid multi-IFSC fan-out structuring and rank mule accounts by freeze priority."""
    return analyze_velocity_splits(
        source_account=payload.source_account,
        transfers=[t.model_dump() for t in payload.transfers],
        window_seconds=payload.window_seconds,
    )
