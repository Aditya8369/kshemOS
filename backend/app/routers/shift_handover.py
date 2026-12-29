from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services.handover_digest import (
    acknowledge_incident_escalation,
    compile_shift_handover_digest,
)

router = APIRouter(prefix="/api/handover", tags=["Officer Shift Handover"])

_require_handover_officer = require_principal_roles(
    "officer", "responder", "supervisor", "commander", "command_officer", "admin"
)


class HandoverExportRequest(BaseModel):
    shift_label: str = Field(
        default="Evening -> Night Watch (20:00 IST)", max_length=100
    )
    outgoing_officer: str = Field(default="PI S. Deshmukh", max_length=100)
    incoming_officer: str = Field(default="PI R. Gokhale", max_length=100)


class AcknowledgeEscalationRequest(BaseModel):
    officer_name: str = Field(default="PI R. Gokhale", max_length=100)


@router.get("/briefing")
def get_current_shift_briefing():
    return compile_shift_handover_digest()


@router.post("/briefing")
def generate_custom_shift_briefing(
    body: HandoverExportRequest,
    principal: Principal = Depends(_require_handover_officer),
):
    return compile_shift_handover_digest(
        shift_label=body.shift_label,
        outgoing_officer=body.outgoing_officer,
        incoming_officer=body.incoming_officer,
    )


@router.post("/incidents/{incident_id}/acknowledge")
def acknowledge_shift_incident(
    incident_id: str,
    body: AcknowledgeEscalationRequest,
    principal: Principal = Depends(_require_handover_officer),
):
    try:
        updated = acknowledge_incident_escalation(
            incident_id=incident_id,
            officer_name=body.officer_name,
        )
        return {"acknowledged": True, "incident": updated}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc