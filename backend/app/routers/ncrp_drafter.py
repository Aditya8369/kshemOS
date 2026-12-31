"""API router for automated 1930 NCRP & Cyber-Cell FIR complaint drafting."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.fir_formatter import ComplaintInput, build_ncrp_packet
from app.services.ncrp_packet_schema import PacketValidationError, compile_validated_ncrp_packet

router = APIRouter(prefix="/api/ncrp-drafter", tags=["ncrp-drafter"])


class NcprDraftRequest(BaseModel):
    complainant_name: str = Field(..., min_length=1)
    complainant_phone: str = Field(..., min_length=5)
    incident_category: str = Field(default="UPI / Digital Arrest Fraud")
    incident_timestamp: str = Field(..., min_length=1)
    amount_inr: float = Field(..., gt=0)
    utr_number: str = Field(default="")
    suspect_vpa_or_account: str = Field(default="")
    suspect_phone: str = Field(default="")
    summary: str = Field(..., min_length=5)


@router.post("/draft")
def draft_ncrp_complaint(payload: NcprDraftRequest) -> dict:
    """Validate incident fields and generate a 1930 NCRP / Cyber-Cell FIR packet."""
    complaint = ComplaintInput(**payload.model_dump())
    return build_ncrp_packet(complaint)


@router.post("/compile-validated")
def compile_validated_ncrp_endpoint(payload: dict):
    """Validate mandatory NCRP/I4C fields and return deterministic hash-stamped packet."""
    try:
        return compile_validated_ncrp_packet(payload)
    except PacketValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={"code": "packet_validation_failed", "errors": exc.errors},
        )
