from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.services.upi_parser import inspect_upi_payload

router = APIRouter(prefix="/api/upi", tags=["UPI & QR Inspector"])


class UpiInspectRequest(BaseModel):
    payload: str = Field(..., min_length=3, max_length=2048)

    @field_validator("payload")
    @classmethod
    def strip_and_validate_payload(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("UPI payload must contain at least 3 non-whitespace characters")
        return cleaned


class UpiFlag(BaseModel):
    code: str
    severity: str
    title: str
    detail: str


class UpiParsedFields(BaseModel):
    payee_vpa: str | None = None
    payee_name: str | None = None
    amount: str | None = None
    transaction_note: str | None = None
    merchant_code: str | None = None
    mode: str | None = None
    org_id: str | None = None
    currency: str | None = None


class UpiInspectResponse(BaseModel):
    scheme: str
    intent: str
    risk_score: int
    risk_band: str
    recommendation: str
    parsed_fields: UpiParsedFields
    flags: list[UpiFlag]


@router.post("/inspect", response_model=UpiInspectResponse)
def inspect_upi_endpoint(body: UpiInspectRequest):
    try:
        return inspect_upi_payload(body.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc