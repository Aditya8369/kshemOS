from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.dlt_header_checker import verify_telecom_identity
from app.services.sim_swap_detector import correlate_sim_and_forwarding

router = APIRouter(prefix="/api/telecom", tags=["TRAI DLT & Caller-ID Verifier"])


class TelecomVerifyRequest(BaseModel):
    sms_header: str = Field(default="", max_length=32)
    caller_number: str = Field(default="", max_length=32)
    claimed_entity: str = Field(default="", max_length=120)


@router.post("/verify")
def verify_telecom_sender_endpoint(body: TelecomVerifyRequest):
    try:
        return verify_telecom_identity(
            sms_header=body.sms_header,
            caller_number=body.caller_number,
            claimed_entity=body.claimed_entity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class SimSwapCorrelateRequest(BaseModel):
    phone_number: str = Field(..., min_length=6, max_length=32)
    sim_swap_timestamp: str | None = None
    forwarding_code: str = Field(default="", max_length=64)
    hours_since_swap: float | None = None


@router.post("/sim-swap-correlate")
def correlate_sim_swap_endpoint(body: SimSwapCorrelateRequest):
    """
    Correlate recent SIM-swap timestamps with silent call-forwarding USSD codes
    (*21# / *401#) and return a 0-100 takeover risk score + carrier-lock USSD codes.
    """
    return correlate_sim_and_forwarding(
        phone_number=body.phone_number,
        sim_swap_timestamp=body.sim_swap_timestamp,
        forwarding_code=body.forwarding_code,
        hours_since_swap=body.hours_since_swap,
    )