from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.chargeback_packager import (
    EVIDENCE_CHECKLIST,
    PORTALS,
    compile_chargeback_packet,
)

router = APIRouter(prefix="/api/chargeback", tags=["RBI Zero-Liability & Chargeback Packager"])


class ChargebackCompileRequest(BaseModel):
    account_holder_name: str = Field(..., min_length=2, max_length=120)
    bank_name: str = Field(..., min_length=2, max_length=120)
    account_or_card_last4: str = Field(default="", max_length=8)
    branch_or_nodal_email: str = Field(default="", max_length=140)
    customer_email: str = Field(default="", max_length=140)
    customer_phone: str = Field(default="", max_length=32)
    transaction_timestamp_iso: str = Field(default="", max_length=64)
    reported_timestamp_iso: str = Field(default="", max_length=64)
    disputed_amount_inr: float = Field(default=0.0, ge=0.0)
    utr_references: list[str] | str = Field(default_factory=list)
    payment_channel: str = Field(default="UPI", max_length=40)
    ncrp_1930_ack: str = Field(default="", max_length=64)
    fir_number: str = Field(default="", max_length=64)
    cyber_insurance_provider: str = Field(default="", max_length=120)
    cyber_insurance_policy_no: str = Field(default="", max_length=80)
    shared_credentials_or_otp: bool = Field(default=False)
    incident_description: str = Field(default="", max_length=4000)


@router.get("/checklist")
def get_chargeback_checklist():
    return {
        "portals": PORTALS,
        "checklist": EVIDENCE_CHECKLIST,
    }


@router.post("/compile")
def compile_chargeback_endpoint(body: ChargebackCompileRequest):
    try:
        return compile_chargeback_packet(
            account_holder_name=body.account_holder_name,
            bank_name=body.bank_name,
            account_or_card_last4=body.account_or_card_last4,
            branch_or_nodal_email=body.branch_or_nodal_email,
            customer_email=body.customer_email,
            customer_phone=body.customer_phone,
            transaction_timestamp_iso=body.transaction_timestamp_iso,
            reported_timestamp_iso=body.reported_timestamp_iso,
            disputed_amount_inr=body.disputed_amount_inr,
            utr_references=body.utr_references,
            payment_channel=body.payment_channel,
            ncrp_1930_ack=body.ncrp_1930_ack,
            fir_number=body.fir_number,
            cyber_insurance_provider=body.cyber_insurance_provider,
            cyber_insurance_policy_no=body.cyber_insurance_policy_no,
            shared_credentials_or_otp=body.shared_credentials_or_otp,
            incident_description=body.incident_description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc