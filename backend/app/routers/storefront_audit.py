from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.merchant_heuristics import audit_storefront_risk
from app.services.storefront_trust_scorer import score_storefront_trust

router = APIRouter(prefix="/api/storefront", tags=["Storefront Risk Auditor"])


class StorefrontTrustRequest(BaseModel):
    domain: str = Field(..., min_length=1, max_length=255)
    domain_age_days: int | None = Field(default=None, ge=0)
    has_return_policy: bool = True
    has_legal_address: bool = True
    discount_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    upi_prepaid_only: bool = False
    whatsapp_only_checkout: bool = False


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


@router.post("/trust-score")
def score_storefront_trust_endpoint(body: StorefrontTrustRequest):
    """Compute a deterministic storefront fraud-risk score and itemized trust deductions."""
    try:
        return score_storefront_trust(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc