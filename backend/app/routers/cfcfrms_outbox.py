"""API router for CFCFRMS (1930) durable outbox, circuit breaker, and DLQ replay."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services.cfcfrms_outbox import CFCFRMSOutboxService

router = APIRouter(prefix="/api/cfcfrms", tags=["cfcfrms-outbox"])
_outbox = CFCFRMSOutboxService()


class OutboxSubmitRequest(BaseModel):
    incident_id: str = Field(..., min_length=3)
    utr_number: str = Field(..., min_length=8)
    beneficiary_ifsc: str = Field(..., min_length=11, max_length=11)
    payload: dict = Field(default_factory=dict)


@router.post("/outbox/submit")
def submit_to_cfcfrms_outbox(
    req: OutboxSubmitRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Idempotently enqueue and dispatch a 1930 CFCFRMS submission."""
    try:
        return _outbox.submit_or_deduplicate(
            incident_id=req.incident_id,
            utr_number=req.utr_number,
            beneficiary_ifsc=req.beneficiary_ifsc,
            payload=req.payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/dlq")
def list_cfcfrms_dlq(
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> dict:
    """List dead-lettered 1930 submissions awaiting replay (supervisor+ only)."""
    return {"items": _outbox.list_dlq()}


@router.post("/dlq/{outbox_id}/replay")
def replay_cfcfrms_dlq(
    outbox_id: str,
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> dict:
    """Replay a dead-lettered 1930 submission (attributed to the verified principal)."""
    try:
        return _outbox.replay_dlq_item(
            outbox_id, actor_id=principal.officer_id or principal.subject
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/circuit-status")
def get_circuit_status(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Return current upstream circuit breaker state."""
    return _outbox.cb.status()
