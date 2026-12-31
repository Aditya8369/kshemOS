from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.grooming_stages import (
    GROOMING_STAGE_DEFINITIONS,
    analyze_grooming_timeline,
    detect_grooming_progression,
)

router = APIRouter(prefix="/api/grooming", tags=["Pig-Butchering Grooming Detector"])


class GroomingEntryInput(BaseModel):
    day: int = Field(default=1, ge=1, le=365)
    event_date: str | None = Field(default=None, max_length=40)
    sender: str = Field(default="Contact", max_length=60)
    message: str = Field(..., min_length=2, max_length=2000)


class GroomingTimelineRequest(BaseModel):
    conversation_entries: list[GroomingEntryInput] = Field(default_factory=list, max_length=100)
    raw_transcript: str = Field(default="", max_length=12000)
    days_elapsed: int = Field(default=0, ge=0, le=365)
    total_deposited_inr: float = Field(default=0.0, ge=0.0)


@router.get("/stages")
def list_grooming_stages():
    return {
        "count": len(GROOMING_STAGE_DEFINITIONS),
        "stages": GROOMING_STAGE_DEFINITIONS,
    }


@router.post("/analyze")
def analyze_grooming_endpoint(body: GroomingTimelineRequest):
    try:
        return analyze_grooming_timeline(
            conversation_entries=[e.model_dump() for e in body.conversation_entries]
            if body.conversation_entries
            else None,
            raw_transcript=body.raw_transcript,
            days_elapsed=body.days_elapsed,
            total_deposited_inr=body.total_deposited_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/timeline/velocity")
def analyze_grooming_velocity_endpoint(body: GroomingTimelineRequest):
    """Classify multi-stage grooming progression, velocity, and interventions."""
    try:
        return detect_grooming_progression(
            conversation_entries=[e.model_dump() for e in body.conversation_entries]
            if body.conversation_entries
            else None,
            raw_transcript=body.raw_transcript,
            days_elapsed=body.days_elapsed,
            total_deposited_inr=body.total_deposited_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc