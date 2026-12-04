from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.notice_generator import (
    BANK_NODAL_DIRECTORY,
    generate_bank_freeze_notice,
)

router = APIRouter(prefix="/api/notices", tags=["Bank Lien & Freeze Notices"])


class DisputedTransactionInput(BaseModel):
    utr: str = Field(..., min_length=4, max_length=64)
    beneficiary_account: str = Field(..., min_length=3, max_length=64)
    ifsc: str = Field(..., min_length=4, max_length=20)
    amount: float = Field(..., gt=0)
    channel: str = Field(default="IMPS", max_length=24)


class FreezeNoticeRequest(BaseModel):
    incident_id: str = Field(..., min_length=2, max_length=40)
    report_id: str | None = Field(default=None, max_length=40)
    complainant_name: str = Field(default="Aggrieved Citizen", max_length=120)
    category: str = Field(default="Digital Arrest / Cyber Extortion", max_length=120)
    region: str = Field(default="Pune", max_length=80)
    suspect_account_id: str = Field(default="ACC-1002", max_length=64)
    bank_code: str = Field(default="ICICI", max_length=40)
    ring_id: str = Field(default="RING-ALPHA-01", max_length=64)
    mule_probability: float = Field(default=0.87, ge=0.0, le=1.0)
    case_summary: str = Field(default="", max_length=1500)
    issuing_officer: str = Field(
        default="Duty Inspector — Cyber Crime Cell", max_length=120
    )
    issuing_unit: str = Field(
        default="District Cyber Police Station", max_length=120
    )
    transactions: list[DisputedTransactionInput] = Field(default_factory=list)


@router.get("/banks")
def list_nodal_banks():
    return {
        "banks": [
            {"code": code, **meta} for code, meta in BANK_NODAL_DIRECTORY.items()
        ]
    }


@router.post("/freeze")
def create_bank_freeze_notice(body: FreezeNoticeRequest):
    try:
        return generate_bank_freeze_notice(
            incident_id=body.incident_id,
            report_id=body.report_id,
            complainant_name=body.complainant_name,
            category=body.category,
            region=body.region,
            suspect_account_id=body.suspect_account_id,
            bank_code=body.bank_code,
            ring_id=body.ring_id,
            mule_probability=body.mule_probability,
            case_summary=body.case_summary,
            issuing_officer=body.issuing_officer,
            issuing_unit=body.issuing_unit,
            transactions=[tx.model_dump() for tx in body.transactions],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc