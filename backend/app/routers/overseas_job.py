from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.overseas_job_verifier import (
    EMIGRATE_CHECKLIST,
    verify_overseas_job_offer,
)

router = APIRouter(prefix="/api/overseas-job", tags=["Overseas Job Offer Verifier"])


class OverseasJobVerifyRequest(BaseModel):
    company_name: str = Field(default="", max_length=140)
    agent_name: str = Field(default="", max_length=140)
    ra_license_number: str = Field(default="", max_length=64)
    hr_email: str = Field(default="", max_length=120)
    destination_country: str = Field(default="", max_length=64)
    offer_letter_text: str = Field(default="", max_length=6000)
    demanded_fee_inr: float = Field(default=0.0, ge=0.0)
    visa_type: str = Field(default="work_visa", max_length=32)


@router.get("/checklist")
def get_emigrate_checklist():
    return {
        "emigrate_portal": "https://emigrate.gov.in",
        "checklist": EMIGRATE_CHECKLIST,
    }


@router.post("/verify")
def verify_overseas_job_endpoint(body: OverseasJobVerifyRequest):
    try:
        return verify_overseas_job_offer(
            company_name=body.company_name,
            agent_name=body.agent_name,
            ra_license_number=body.ra_license_number,
            hr_email=body.hr_email,
            destination_country=body.destination_country,
            offer_letter_text=body.offer_letter_text,
            demanded_fee_inr=body.demanded_fee_inr,
            visa_type=body.visa_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc