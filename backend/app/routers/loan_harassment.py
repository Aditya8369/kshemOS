from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.loan_app_checker import audit_loan_harassment
from app.services.loan_harassment_classifier import classify_loan_harassment_evidence

router = APIRouter(prefix="/api/loan-guard", tags=["Loan App Harassment Auditor"])


class LoanClassifyRequest(BaseModel):
    messages: list[str] = Field(default_factory=list)
    call_count_24h: int = Field(default=0, ge=0)
    requested_permissions: list[str] = Field(default_factory=list)
    third_party_contacted: bool = False


class LoanHarassmentRequest(BaseModel):
    app_or_lender_name: str = Field(default="", max_length=140)
    message_text: str = Field(default="", max_length=5000)
    recovery_contact: str = Field(default="", max_length=120)
    claimed_rbi_cor: str = Field(default="", max_length=40)
    disputed_amount_inr: float = Field(default=0.0, ge=0.0)


@router.post("/audit")
def audit_loan_harassment_endpoint(body: LoanHarassmentRequest):
    try:
        return audit_loan_harassment(
            app_or_lender_name=body.app_or_lender_name,
            message_text=body.message_text,
            recovery_contact=body.recovery_contact,
            claimed_rbi_cor=body.claimed_rbi_cor,
            disputed_amount_inr=body.disputed_amount_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/classify")
def classify_loan_harassment_endpoint(body: LoanClassifyRequest):
    """Classify extortion threats, contact-scraping signals, and attach RBI/IT Act grievance guidance."""
    return classify_loan_harassment_evidence(**body.model_dump())