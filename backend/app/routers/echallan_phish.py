from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.echallan_phish_detector import (
    OFFICIAL_ECHALLAN_GUIDE,
    verify_echallan_notice,
)

router = APIRouter(prefix="/api/echallan", tags=["Fake e-Challan Phishing Detector"])


class EchallanVerifyRequest(BaseModel):
    sms_text: str = Field(default="", max_length=4000)
    payment_url: str = Field(default="", max_length=500)
    challan_number: str = Field(default="", max_length=40)
    attachment_name: str = Field(default="", max_length=140)
    sender_number_or_header: str = Field(default="", max_length=64)


@router.get("/guide")
def get_official_echallan_guide():
    return OFFICIAL_ECHALLAN_GUIDE


@router.post("/verify")
def verify_echallan_endpoint(body: EchallanVerifyRequest):
    try:
        return verify_echallan_notice(
            sms_text=body.sms_text,
            payment_url=body.payment_url,
            challan_number=body.challan_number,
            attachment_name=body.attachment_name,
            sender_number_or_header=body.sender_number_or_header,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc