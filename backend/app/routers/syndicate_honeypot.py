"""
FastAPI Router for Autonomous Conversational Honeypot Agent.
Prefix: /api/honeypot
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Path

from app.models import (
    HoneypotFreezeMulesRequest,
    HoneypotMessageRequest,
    SyndicateHoneypotPersona,
    HoneypotSessionResponse,
    HoneypotSessionStartRequest,
    HoneypotSessionSummary,
)
from app.services import syndicate_honeypot

router = APIRouter(prefix="/api/honeypot", tags=["Autonomous Conversational Honeypot"])


@router.get("/personas", response_model=List[SyndicateHoneypotPersona])
def get_available_personas_endpoint():
    """Retrieve pre-configured citizen honeypot personas available for deployment."""
    return list(syndicate_honeypot.PRECONFIGURED_PERSONAS.values())


@router.post("/sessions/start", response_model=HoneypotSessionResponse)
def start_honeypot_session_endpoint(payload: HoneypotSessionStartRequest):
    """
    Launch an autonomous conversational honeypot session:
    - Pins selected citizen persona (e.g. Ramesh Sharma, Aarav Gupta).
    - Sets initial engagement state and targeted extraction goals.
    - If initial scammer message provided, automatically extracts entities and crafts reply.
    """
    try:
        return syndicate_honeypot.start_honeypot_session(payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to start honeypot session: {exc}")


@router.post("/sessions/{session_id}/message", response_model=HoneypotSessionResponse)
def send_scammer_message_endpoint(
    session_id: str = Path(..., description="Active honeypot session ID"),
    payload: HoneypotMessageRequest = ...,
):
    """
    Deliver scammer message to honeypot agent:
    - Runs extract_syndicate_entities() on message text for direct triage piping.
    - Auto-creates/syncs incident in Officer Feed.
    - Updates Fraud Graph nodes and cluster correlations.
    - Generates next persona response with targeted extraction questions (deposit account, APK link, manager).
    """
    try:
        return syndicate_honeypot.process_scammer_message(session_id, payload.scammer_message)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Honeypot turn processing error: {exc}")


@router.get("/sessions", response_model=List[HoneypotSessionSummary])
def list_honeypot_sessions_endpoint():
    """List all deployed conversational honeypot sessions with status and indicator counts."""
    return syndicate_honeypot.list_honeypot_sessions()


@router.get("/sessions/{session_id}", response_model=HoneypotSessionResponse)
def get_honeypot_session_detail_endpoint(session_id: str = Path(..., description="Honeypot session ID")):
    """Retrieve full transcript, state machine progress, and harvested indicators for a session."""
    try:
        return syndicate_honeypot.get_honeypot_session(session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve honeypot session: {exc}")


@router.post("/sessions/{session_id}/freeze-mules")
def freeze_session_mules_endpoint(
    session_id: str = Path(..., description="Honeypot session ID"),
    payload: HoneypotFreezeMulesRequest = HoneypotFreezeMulesRequest(),
):
    """
    Execute Section 102 CrPC / 106 BNSS provisional debit freezes for all mule
    bank accounts and UPI VPAs harvested by the honeypot in this session.
    """
    try:
        return syndicate_honeypot.freeze_harvested_mules_for_session(
            session_id=session_id,
            officer_badge_id=payload.officer_badge_id or "CYBER-INV-7749",
            officer_name=payload.officer_name or "Inspector R. K. Sharma",
            police_station=payload.police_station or "Special Cyber Crime Police Station, Central District",
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Mule freeze dispatch error: {exc}")
