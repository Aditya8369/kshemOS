from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.cooloff_policy import (
    evaluate_beneficiary_cooloff_with_graph,
    evaluate_transfer_cooloff,
    record_cooloff_outcome,
    request_guardian_verification,
)

router = APIRouter(prefix="/api/cooloff", tags=["Transfer Cool-Off Guard"])


class CoolOffEvaluateRequest(BaseModel):
    amount_inr: float = Field(..., gt=0)
    beneficiary_name: str = Field(default="", max_length=120)
    beneficiary_vpa_or_account: str = Field(default="", max_length=120)
    is_first_time_beneficiary: bool = Field(default=True)
    on_active_call: bool = Field(default=False)
    instructed_urgency: bool = Field(default=False)
    asked_for_secrecy: bool = Field(default=False)
    liquidating_savings_or_fd: bool = Field(default=False)
    transfer_reason: str = Field(default="", max_length=500)


class GuardianCheckRequest(BaseModel):
    guardian_name: str = Field(..., min_length=1, max_length=100)
    guardian_phone: str = Field(..., min_length=6, max_length=32)


class CoolOffResolveRequest(BaseModel):
    action: str = Field(..., min_length=4, max_length=16)
    guardian_confirmed: bool = Field(default=False)


@router.post("/evaluate")
def evaluate_transfer_gate(body: CoolOffEvaluateRequest):
    return evaluate_transfer_cooloff(
        amount_inr=body.amount_inr,
        beneficiary_name=body.beneficiary_name,
        beneficiary_vpa_or_account=body.beneficiary_vpa_or_account,
        is_first_time_beneficiary=body.is_first_time_beneficiary,
        on_active_call=body.on_active_call,
        instructed_urgency=body.instructed_urgency,
        asked_for_secrecy=body.asked_for_secrecy,
        liquidating_savings_or_fd=body.liquidating_savings_or_fd,
        transfer_reason=body.transfer_reason,
    )


@router.post("/{session_id}/guardian-check")
def trigger_guardian_check(session_id: str, body: GuardianCheckRequest):
    try:
        return request_guardian_verification(
            session_id=session_id,
            guardian_name=body.guardian_name,
            guardian_phone=body.guardian_phone,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


policy_cooloff_router = APIRouter(prefix="/api/policy", tags=["Transfer Cool-Off Policy"])


@policy_cooloff_router.post("/cooloff-evaluate")
def evaluate_policy_cooloff_endpoint(body: CoolOffEvaluateRequest):
    """
    Cross-check target VPA/account against fraud_graph.py and reputation_registry.py,
    returning cooloff_seconds, risk rationale, and a 3-question scam self-check.
    """
    return evaluate_beneficiary_cooloff_with_graph(
        beneficiary_vpa_or_account=body.beneficiary_vpa_or_account,
        amount_inr=body.amount_inr,
        on_active_call=body.on_active_call,
    )


@router.post("/{session_id}/resolve")
def resolve_cooloff_gate(session_id: str, body: CoolOffResolveRequest):
    try:
        return record_cooloff_outcome(
            session_id=session_id,
            action=body.action,
            guardian_confirmed=body.guardian_confirmed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


policy_cooloff_router = APIRouter(prefix="/api/policy", tags=["Transfer Cool-Off Policy"])


@policy_cooloff_router.post("/cooloff-evaluate")
def evaluate_policy_cooloff_endpoint(body: CoolOffEvaluateRequest):
    """
    Cross-check target VPA/account against fraud_graph.py and reputation_registry.py,
    returning cooloff_seconds, risk rationale, and a 3-question scam self-check.
    """
    return evaluate_beneficiary_cooloff_with_graph(
        beneficiary_vpa_or_account=body.beneficiary_vpa_or_account,
        amount_inr=body.amount_inr,
        on_active_call=body.on_active_call,
    )