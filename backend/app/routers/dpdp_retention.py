"""API router for DPDP Act 2023 automated retention TTL and cryptographic erasure."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.dpdp_retention import dpdp_retention_enforcer

router = APIRouter(prefix="/api/dpdp/retention", tags=["dpdp-retention"])


class RetentionRegisterRequest(BaseModel):
    record_id: str = Field(..., min_length=1)
    category: str = Field(default="closed_triage")
    pii_payload: str = Field(..., min_length=1)
    legal_hold: bool = False


class LegalHoldRequest(BaseModel):
    legal_hold: bool


class SweepRequest(BaseModel):
    dry_run: bool = True


@router.post("/register")
def register_retention_record(payload: RetentionRegisterRequest) -> dict:
    """Encrypt and register a PII record under a DPDP retention policy."""
    return dpdp_retention_enforcer.register_record(**payload.model_dump())


@router.post("/{record_id}/legal-hold")
def toggle_legal_hold(record_id: str, payload: LegalHoldRequest) -> dict:
    """Enable or release legal hold on a retention record."""
    try:
        return dpdp_retention_enforcer.set_legal_hold(record_id, payload.legal_hold)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/sweep")
def run_retention_sweep(payload: SweepRequest) -> dict:
    """Dry-run or execute cryptographic erasure for expired non-held records."""
    return dpdp_retention_enforcer.sweep(dry_run=payload.dry_run)
