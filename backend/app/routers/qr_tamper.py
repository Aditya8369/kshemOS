from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.qr_tamper_detector import (
    SAFETY_CHECKLIST,
    verify_qr_standee_integrity,
)

router = APIRouter(prefix="/api/qr-tamper", tags=["Merchant UPI QR Tamper Detector"])


class QrTamperVerifyRequest(BaseModel):
    decoded_qr_uri: str = Field(default="", max_length=1000)
    decoded_pa: str = Field(default="", max_length=160)
    decoded_pn: str = Field(default="", max_length=160)
    expected_shop_name: str = Field(default="", max_length=160)
    expected_vpa: str = Field(default="", max_length=160)
    merchant_category_code: str = Field(default="", max_length=16)


@router.get("/checklist")
def get_qr_safety_checklist():
    return {"checklist": SAFETY_CHECKLIST}


@router.post("/verify")
def verify_qr_tamper_endpoint(body: QrTamperVerifyRequest):
    try:
        return verify_qr_standee_integrity(
            decoded_qr_uri=body.decoded_qr_uri,
            decoded_pa=body.decoded_pa,
            decoded_pn=body.decoded_pn,
            expected_shop_name=body.expected_shop_name,
            expected_vpa=body.expected_vpa,
            merchant_category_code=body.merchant_category_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc