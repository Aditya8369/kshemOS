from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.tax_phish_analyzer import (
    OFFICIAL_TAX_GUIDE,
    analyze_tax_phish,
)

router = APIRouter(prefix="/api/tax-phish", tags=["Tax & GST Refund Phishing Analyzer"])


class TaxPhishAnalyzeRequest(BaseModel):
    message_text: str = Field(default="", max_length=5000)
    sender_email_or_header: str = Field(default="", max_length=140)
    claimed_url: str = Field(default="", max_length=500)
    notice_type: str = Field(default="income_tax_refund", max_length=40)
    asks_netbanking_login: bool = Field(default=False)
    asks_pan_or_aadhaar_form: bool = Field(default=False)


@router.get("/guide")
def get_official_tax_guide():
    return OFFICIAL_TAX_GUIDE


@router.post("/analyze")
def analyze_tax_phish_endpoint(body: TaxPhishAnalyzeRequest):
    try:
        return analyze_tax_phish(
            message_text=body.message_text,
            sender_email_or_header=body.sender_email_or_header,
            claimed_url=body.claimed_url,
            notice_type=body.notice_type,
            asks_netbanking_login=body.asks_netbanking_login,
            asks_pan_or_aadhaar_form=body.asks_pan_or_aadhaar_form,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc