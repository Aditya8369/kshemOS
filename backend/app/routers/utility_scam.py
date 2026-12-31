from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.utility_scam_blocker import (
    DISCOM_HELPLINE_DIRECTORY,
    check_utility_scam_sms,
)

router = APIRouter(prefix="/api/utility-scam", tags=["Utility Bill SMS Scam Blocker"])


class UtilityScamCheckRequest(BaseModel):
    sms_text: str = Field(default="", max_length=4000)
    sender_number_or_header: str = Field(default="", max_length=64)
    callback_number: str = Field(default="", max_length=64)


@router.get("/directory")
def get_discom_helpline_directory():
    return {
        "count": len(DISCOM_HELPLINE_DIRECTORY),
        "discoms": DISCOM_HELPLINE_DIRECTORY,
    }


@router.post("/check")
def check_utility_scam_endpoint(body: UtilityScamCheckRequest):
    try:
        return check_utility_scam_sms(
            sms_text=body.sms_text,
            sender_number_or_header=body.sender_number_or_header,
            callback_number=body.callback_number,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc