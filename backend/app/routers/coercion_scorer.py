"""API router for multilingual voice-to-transcript coercion scoring."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.transcript_analyzer import analyze_transcript

router = APIRouter(prefix="/api/coercion-scorer", tags=["coercion-scorer"])


class TranscriptRequest(BaseModel):
    segments: list[str] = Field(..., min_length=1, description="Transcript lines or utterances")


@router.post("/analyze")
def score_transcript(payload: TranscriptRequest) -> dict:
    """Analyze multilingual transcript segments for scam coercion cues."""
    return analyze_transcript(payload.segments)
