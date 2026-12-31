from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.aeps_fraud_detector import (
    UIDAI_BIOMETRIC_LOCK_GUIDE,
    analyze_aeps_transaction,
)

router = APIRouter(prefix="/api/aeps", tags=["AePS & Micro-ATM Fraud Shield"])


class AepsAnalyzeRequest(BaseModel):
    rrn: str = Field(default="", max_length=32)
    bc_agent_id: str = Field(default="", max_length=32)
    terminal_location: str = Field(default="", max_length=120)
    customer_home_state: str = Field(default="Maharashtra", max_length=64)
    amount_inr: float = Field(default=10000.0, ge=0.0)
    txn_hour_ist: int = Field(default=2, ge=0, le=23)
    failed_biometric_attempts: int = Field(default=0, ge=0, le=20)
    liveness_check_passed: bool = Field(default=True)
    spoof_score_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    device_type: str = Field(default="L1_RD_REGISTERED", max_length=40)
    customer_present_at_terminal: bool = Field(default=False)


@router.get("/lock-guide")
def get_uidai_biometric_lock_guide():
    return UIDAI_BIOMETRIC_LOCK_GUIDE


@router.post("/analyze")
def analyze_aeps_endpoint(body: AepsAnalyzeRequest):
    try:
        return analyze_aeps_transaction(
            rrn=body.rrn,
            bc_agent_id=body.bc_agent_id,
            terminal_location=body.terminal_location,
            customer_home_state=body.customer_home_state,
            amount_inr=body.amount_inr,
            txn_hour_ist=body.txn_hour_ist,
            failed_biometric_attempts=body.failed_biometric_attempts,
            liveness_check_passed=body.liveness_check_passed,
            spoof_score_pct=body.spoof_score_pct,
            device_type=body.device_type,
            customer_present_at_terminal=body.customer_present_at_terminal,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc