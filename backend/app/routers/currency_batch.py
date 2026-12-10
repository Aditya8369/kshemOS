from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.serial_auditor import (
    KNOWN_COUNTERFEIT_SERIES,
    audit_currency_batch,
)

router = APIRouter(prefix="/api/currency-batch", tags=["Currency Serial Batch Auditor"])


class CurrencyNoteEntry(BaseModel):
    serial_number: str = Field(..., min_length=1, max_length=24)
    denomination: int = Field(default=500, gt=0)


class BatchAuditRequest(BaseModel):
    officer_name: str = Field(
        default="Duty Officer — Cash Forensics Desk", max_length=120
    )
    location: str = Field(
        default="Pune Cyber & Economic Offences Unit", max_length=120
    )
    notes: list[CurrencyNoteEntry] = Field(..., min_length=1, max_length=500)


@router.get("/watch-ranges")
def list_counterfeit_serial_ranges():
    return {
        "count": len(KNOWN_COUNTERFEIT_SERIES),
        "ranges": KNOWN_COUNTERFEIT_SERIES,
    }


@router.post("/audit")
def audit_currency_batch_endpoint(body: BatchAuditRequest):
    try:
        return audit_currency_batch(
            notes=[n.model_dump() for n in body.notes],
            officer_name=body.officer_name,
            location=body.location,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc