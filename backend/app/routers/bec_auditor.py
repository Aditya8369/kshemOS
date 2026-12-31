from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.bec_invoice_auditor import (
    BEC_VERIFICATION_CHECKLIST,
    audit_bec_invoice_request,
)

router = APIRouter(prefix="/api/bec", tags=["BEC & Vendor Invoice Auditor"])


class BecAuditRequest(BaseModel):
    vendor_name: str = Field(default="", max_length=140)
    known_vendor_domain: str = Field(default="", max_length=140)
    sender_email: str = Field(default="", max_length=160)
    reply_to_email: str = Field(default="", max_length=160)
    raw_headers: str = Field(default="", max_length=8000)
    spf_status: str = Field(default="", max_length=24)
    dkim_status: str = Field(default="", max_length=24)
    dmarc_status: str = Field(default="", max_length=24)
    known_account_last4: str = Field(default="", max_length=8)
    new_account_number: str = Field(default="", max_length=32)
    known_ifsc: str = Field(default="", max_length=16)
    new_ifsc: str = Field(default="", max_length=16)
    invoice_number: str = Field(default="", max_length=64)
    invoice_amount_inr: float = Field(default=0.0, ge=0.0)
    email_body: str = Field(default="", max_length=6000)


@router.get("/checklist")
def get_bec_checklist():
    return {"checklist": BEC_VERIFICATION_CHECKLIST}


@router.post("/audit-invoice")
def audit_bec_invoice_endpoint(body: BecAuditRequest):
    try:
        return audit_bec_invoice_request(
            vendor_name=body.vendor_name,
            known_vendor_domain=body.known_vendor_domain,
            sender_email=body.sender_email,
            reply_to_email=body.reply_to_email,
            raw_headers=body.raw_headers,
            spf_status=body.spf_status,
            dkim_status=body.dkim_status,
            dmarc_status=body.dmarc_status,
            known_account_last4=body.known_account_last4,
            new_account_number=body.new_account_number,
            known_ifsc=body.known_ifsc,
            new_ifsc=body.new_ifsc,
            invoice_number=body.invoice_number,
            invoice_amount_inr=body.invoice_amount_inr,
            email_body=body.email_body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc