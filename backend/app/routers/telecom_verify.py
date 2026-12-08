from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.dlt_header_checker import verify_telecom_identity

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