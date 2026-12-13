"""API router for adaptive SLA escalation, breach sweep broadcast & shift handoff."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services import incident_event_bridge
from app.services.sla_escalation import sla_engine

router = APIRouter(prefix="/api/sla", tags=["sla-escalation"])


class RegisterSLARequest(BaseModel):
    incident_id: str = Field(..., min_length=1)
    severity: str = Field(default="P1")
    assigned_officer: str = Field(..., min_length=1)


@router.post("/incidents")
def register_sla_incident(
    payload: RegisterSLARequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Register an incident under priority-weighted SLA tracking."""
    return sla_engine.register_incident(**payload.model_dump())


@router.post("/incidents/{incident_id}/ack")
def acknowledge_sla_incident(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Acknowledge an incident to stop SLA escalation."""
    try:
        return sla_engine.acknowledge(incident_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/evaluate")
def evaluate_sla_breaches(
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin", "officer", "responder")
    ),
) -> dict:
    """Evaluate active incidents, broadcast newly triggered escalations, and return summary."""
    return incident_event_bridge.evaluate_sla_and_broadcast()


@router.get("/handoff/{officer_id}")
def get_shift_handoff(
    officer_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Generate a deterministic shift-handoff digest for an outgoing officer."""
    if (
        principal.role not in {"supervisor", "commander", "command_officer", "admin"}
        and officer_id != (principal.officer_id or principal.subject)
    ):
        raise HTTPException(status_code=403, detail="Cannot view another officer's shift handoff")
    return sla_engine.generate_shift_handoff(officer_id)