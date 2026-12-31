from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.loan_harassment_shield import (
    KNOWN_NBFC_REGISTRY,
    PERMISSION_REVOCATION_GUIDE,
    triage_loan_app_harassment,
)

router = APIRouter(prefix="/api/loan-shield", tags=["Loan Harassment Shield"])


class LoanShieldTriageRequest(BaseModel):
    app_name: str = Field(default="", max_length=140)
    apk_package: str = Field(default="", max_length=140)
    play_store_url: str = Field(default="", max_length=500)
    claimed_nbfc: str = Field(default="", max_length=140)
    harassment_contact: str = Field(default="", max_length=140)
    demanded_amount_inr: float = Field(default=0.0, ge=0.0)
    evidence_text: str = Field(default="", max_length=6000)


@router.get("/registry")
def get_nbfc_registry_and_guide():
    return {
        "nbfc_registry": [
            {"key": k, **v} for k, v in KNOWN_NBFC_REGISTRY.items()
        ],
        "permission_revocation_guide": PERMISSION_REVOCATION_GUIDE,
    }


@router.post("/triage")
def triage_loan_harassment_endpoint(body: LoanShieldTriageRequest):
    try:
        return triage_loan_app_harassment(
            app_name=body.app_name,
            apk_package=body.apk_package,
            play_store_url=body.play_store_url,
            claimed_nbfc=body.claimed_nbfc,
            harassment_contact=body.harassment_contact,
            demanded_amount_inr=body.demanded_amount_inr,
            evidence_text=body.evidence_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/classify")
def classify_loan_harassment_endpoint(body: LoanClassifyRequest):
    """Classify extortion threats, contact-scraping signals, and attach RBI/IT Act grievance guidance."""
    return classify_loan_harassment_evidence(**body.model_dump())