from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.charity_fraud_verifier import (
    OFFICIAL_CHARITY_DIRECTORY,
    VERIFICATION_CHECKLIST,
    verify_charity_campaign,
)

router = APIRouter(prefix="/api/charity-fraud", tags=["Charity & Crowdfunding Fraud Verifier"])


class CharityVerifyRequest(BaseModel):
    campaign_name: str = Field(default="", max_length=160)
    campaign_url: str = Field(default="", max_length=500)
    claimed_80g_urn: str = Field(default="", max_length=32)
    claimed_fcra_id: str = Field(default="", max_length=32)
    domain_age_days: int = Field(default=365, ge=0, le=10000)
    beneficiary_account_type: str = Field(default="trust_or_hospital", max_length=40)
    upi_vpa: str = Field(default="", max_length=140)
    payee_name: str = Field(default="", max_length=140)
    appeal_text: str = Field(default="", max_length=5000)


@router.get("/directory")
def get_official_charity_directory():
    return {
        "directory": OFFICIAL_CHARITY_DIRECTORY,
        "checklist": VERIFICATION_CHECKLIST,
    }


@router.post("/verify")
def verify_charity_campaign_endpoint(body: CharityVerifyRequest):
    try:
        return verify_charity_campaign(
            campaign_name=body.campaign_name,
            campaign_url=body.campaign_url,
            claimed_80g_urn=body.claimed_80g_urn,
            claimed_fcra_id=body.claimed_fcra_id,
            domain_age_days=body.domain_age_days,
            beneficiary_account_type=body.beneficiary_account_type,
            upi_vpa=body.upi_vpa,
            payee_name=body.payee_name,
            appeal_text=body.appeal_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc