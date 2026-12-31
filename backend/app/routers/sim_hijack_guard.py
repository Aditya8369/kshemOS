from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.mmi_code_analyzer import (
    HIJACK_PREVENTION_CHECKLIST,
    analyze_mmi_dialer_string,
)
from app.services.sim_forwarding_correlator import correlate_sim_and_forwarding

router = APIRouter(prefix="/api/sim-guard", tags=["SIM-Swap & Call Forwarding Guard"])


class SimForwardingCorrelateRequest(BaseModel):
    events: list[dict] = Field(default_factory=list)
    window_minutes: int = Field(default=120, ge=1, le=1440)


class MmiAnalyzeRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    carrier: str = Field(default="generic", max_length=32)


@router.get("/checklist")
def get_hijack_prevention_checklist():
    return {
        "master_cancel_gsm": "##002#",
        "master_cancel_jio": "*413",
        "status_check_code": "*#21#",
        "checklist": HIJACK_PREVENTION_CHECKLIST,
    }


@router.post("/analyze")
def analyze_mmi_code_endpoint(body: MmiAnalyzeRequest):
    try:
        return analyze_mmi_dialer_string(
            raw_code=body.code,
            carrier=body.carrier,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/correlate")
def correlate_sim_forwarding_endpoint(body: SimForwardingCorrelateRequest):
    """Correlate SIM-swap events, USSD call-forwarding codes, and banking/OTP anomalies."""
    try:
        return correlate_sim_and_forwarding(body.events, window_minutes=body.window_minutes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc