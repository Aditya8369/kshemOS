"""API router for DPDP Act 2023 automated retention TTL and cryptographic erasure."""

from fastapi import APIRouter, HTTPException, Query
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


class NamedLegalHoldRequest(BaseModel):
    hold_id: str = Field(..., min_length=1)
    reason: str = ""
    actor_id: str = "system"


class SweepRequest(BaseModel):
    dry_run: bool = True
    actor_id: str = "system"


@router.post("/register")
def register_retention_record(payload: RetentionRegisterRequest) -> dict:
    """Encrypt and register a PII record under a DPDP retention policy."""
    try:
        return dpdp_retention_enforcer.register_record(**payload.model_dump())
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{record_id}/legal-hold")
def toggle_legal_hold(record_id: str, payload: LegalHoldRequest) -> dict:
    """Enable or release legal hold on a retention record."""
    try:
        return dpdp_retention_enforcer.set_legal_hold(record_id, payload.legal_hold)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{record_id}/holds")
def place_named_legal_hold(record_id: str, payload: NamedLegalHoldRequest) -> dict:
    """Place a named evidentiary legal hold blocking cryptographic erasure."""
    try:
        return dpdp_retention_enforcer.place_legal_hold(record_id=record_id, **payload.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/sweep")
def run_retention_sweep(payload: SweepRequest) -> dict:
    """Dry-run or execute cryptographic erasure for expired non-held records."""
    return dpdp_retention_enforcer.sweep(dry_run=payload.dry_run, actor_id=payload.actor_id)


@router.get("/verify/{record_id}")
def verify_erasure_status(record_id: str) -> dict:
    """Verify zero live DEK material remains and return the immutable zero-PII tombstone."""
    try:
        return dpdp_retention_enforcer.verify_erasure(record_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/tombstones")
def list_erasure_tombstones(limit: int = Query(default=100, ge=1, le=500)) -> dict:
    """Return zero-PII erasure tombstones for compliance audits."""
    return {"tombstones": dpdp_retention_enforcer.list_tombstones(limit=limit)}
