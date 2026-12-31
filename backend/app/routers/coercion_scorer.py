"""API router for multilingual voice-to-transcript coercion scoring."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.coercion_cadence import analyze_coercion_cadence
from app.services.transcript_analyzer import analyze_coercion_tactics, analyze_transcript

router = APIRouter(prefix="/api/coercion-scorer", tags=["coercion-scorer"])


class TranscriptRequest(BaseModel):
    segments: list[str] = Field(..., min_length=1, description="Transcript lines or utterances")


@router.post("/analyze")
def score_transcript(payload: TranscriptRequest) -> dict:
    """Analyze multilingual transcript segments for scam coercion cues."""
    return analyze_transcript(payload.segments)


@router.post("/cadence")
def score_transcript_cadence(payload: TranscriptRequest) -> dict:
    """Track escalating urgency, isolation, and deadline pressure across transcript turns."""
    return analyze_coercion_cadence(payload.segments)


transcript_coercion_router = APIRouter(prefix="/api/transcript", tags=["Coercion & Psychological Pressure"])


@transcript_coercion_router.post("/analyze-coercion")
def analyze_coercion_endpoint(payload: TranscriptRequest) -> dict:
    """Return per-line tactic tags (ISOLATION, AUTHORITY_THREAT, FINANCIAL_URGENCY), span offsets, and overall coercion index."""
    return analyze_coercion_tactics(payload.segments)
