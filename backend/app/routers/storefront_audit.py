from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.merchant_heuristics import audit_storefront_risk

router = APIRouter(prefix="/api/storefront", tags=["Storefront Risk Auditor"])


class StorefrontAuditRequest(BaseModel):
    store_name: str = Field(default="", max_length=120)
    store_url: str = Field(default="", max_length=500)
    gstin: str = Field(default="", max_length=20)
    registered_address: str = Field(default="", max_length=300)
    support_email: str = Field(default="", max_length=120)
    return_policy_text: str = Field(default="", max_length=4000)
    mrp_inr: float = Field(default=0.0, ge=0.0)
    sale_price_inr: float = Field(default=0.0, ge=0.0)
    prepaid_only: bool = Field(default=False)
    cod_available: bool = Field(default=True)
    whatsapp_checkout_only: bool = Field(default=False)
    has_social_proof_only: bool = Field(default=False)


@router.post("/audit")
def audit_storefront_endpoint(body: StorefrontAuditRequest):
    try:
        return audit_storefront_risk(
            store_name=body.store_name,
            store_url=body.store_url,
            gstin=body.gstin,
            registered_address=body.registered_address,
            support_email=body.support_email,
            return_policy_text=body.return_policy_text,
            mrp_inr=body.mrp_inr,
            sale_price_inr=body.sale_price_inr,
            prepaid_only=body.prepaid_only,
            cod_available=body.cod_available,
            whatsapp_checkout_only=body.whatsapp_checkout_only,
            has_social_proof_only=body.has_social_proof_only,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc