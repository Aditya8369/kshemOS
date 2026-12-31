"""
FastAPI Router for Interactive Scam-Baiting Honeypot & Citizen Roleplay Simulator.

Endpoints:
- GET  /api/honeypot/scenarios
- POST /api/honeypot/session
- POST /api/honeypot/session/{session_id}/reply
- GET  /api/honeypot/session/{session_id}/debrief
- POST /api/honeypot/extract-iocs
- GET  /api/honeypot/intel-feed
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel, Field

from app.services import honeypot_engine
from app.services.honeypot_ttp_telemetry import extract_honeypot_ttp_telemetry
from app.services.honeypot_engine import (
    HoneypotNotFoundError,
    HoneypotValidationError,
)

router = APIRouter(
    prefix="/api/honeypot",
    tags=["Interactive Scam-Baiting Honeypot Simulator"],
)


class HoneypotRoleplayStartRequest(BaseModel):
    scenario_id: str = Field(..., min_length=1, max_length=80)
    citizen_alias: str = Field(default="Citizen Participant", max_length=80)


class HoneypotRoleplayReplyRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    pasted_scammer_transcript: Optional[str] = Field(default=None, max_length=5000)
    end_session: bool = False


class HoneypotTranscriptExtractRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=10000)
    scenario_id: str = Field(default="custom_transcript", max_length=80)
    ingest_to_graph: bool = True


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HoneypotNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, HoneypotValidationError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail=f"Honeypot simulator error: {exc}")


@router.get("/scenarios")
def list_honeypot_scenarios():
    """List supported multi-turn scam roleplay playbooks."""
    return {"scenarios": honeypot_engine.list_scenarios()}


@router.post("/session", status_code=201)
def create_honeypot_roleplay_session(payload: HoneypotRoleplayStartRequest):
    """Start a stateful multi-turn scammer roleplay simulation session."""
    try:
        return honeypot_engine.start_session(
            payload.scenario_id,
            citizen_alias=payload.citizen_alias,
        )
    except (HoneypotNotFoundError, HoneypotValidationError) as exc:
        raise _translate_error(exc) from exc


@router.post("/session/{session_id}/reply")
def reply_honeypot_roleplay_session(
    payload: HoneypotRoleplayReplyRequest,
    session_id: str = Path(..., description="Roleplay simulator session ID"),
):
    """Submit a citizen response, update pressure & resilience, and get next scammer turn."""
    try:
        return honeypot_engine.process_reply(
            session_id,
            payload.message,
            pasted_scammer_transcript=payload.pasted_scammer_transcript,
            end_session=payload.end_session,
        )
    except (HoneypotNotFoundError, HoneypotValidationError) as exc:
        raise _translate_error(exc) from exc


@router.get("/session/{session_id}/debrief")
def debrief_honeypot_roleplay_session(
    session_id: str = Path(..., description="Roleplay simulator session ID"),
):
    """Return vulnerability debrief, resilience score, mistakes, and Fraud Graph IOC payload."""
    try:
        return honeypot_engine.get_session_debrief(session_id)
    except (HoneypotNotFoundError, HoneypotValidationError) as exc:
        raise _translate_error(exc) from exc


@router.post("/extract-iocs")
def extract_transcript_iocs(payload: HoneypotTranscriptExtractRequest):
    """Extract IOCs and tactic tags from a pasted scammer transcript and bridge to Fraud Graph."""
    try:
        return honeypot_engine.analyze_pasted_transcript(
            payload.transcript,
            scenario_id=payload.scenario_id,
            ingest_to_graph=payload.ingest_to_graph,
        )
    except HoneypotValidationError as exc:
        raise _translate_error(exc) from exc


@router.get("/intel-feed")
def list_honeypot_intel_feed():
    """Return harvested honeypot IOC intelligence for Officer Copilot & Fraud Graph analysts."""
    return {"items": honeypot_engine.get_intel_feed()}


@router.post("/ttp-telemetry")
def extract_session_ttp_telemetry(payload: dict):
    """Extract deduplicated IOCs, tactic cues, and engagement-duration telemetry."""
    try:
        return extract_honeypot_ttp_telemetry(
            messages=payload.get("messages", []),
            session_id=str(payload.get("session_id") or ""),
            syndicate_id=payload.get("syndicate_id"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
