"""API router for DPDP Act 2023 automated retention TTL and cryptographic erasure."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services.dpdp_retention import dpdp_retention_enforcer

router = APIRouter(prefix="/api/dpdp/retention", tags=["dpdp-retention"])

# Erasure, holds and PII registration are privileged compliance operations.
_PRIVILEGED_ROLES = ("supervisor", "commander", "command_officer", "admin")
_READ_ROLES = ("officer", "supervisor", "commander", "command_officer", "admin")


def _actor(principal: Principal) -> str:
    return principal.officer_id or principal.subject or "unknown"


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


class SweepRequest(BaseModel):
    dry_run: bool = True


@router.post("/register")
def register_retention_record(
    payload: RetentionRegisterRequest,
    principal: Principal = Depends(require_principal_roles(*_PRIVILEGED_ROLES)),
) -> dict:
    """Encrypt and register a PII record under a DPDP retention policy."""
    try:
        return dpdp_retention_enforcer.register_record(**payload.model_dump())
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{record_id}/legal-hold")
def toggle_legal_hold(
    record_id: str,
    payload: LegalHoldRequest,
    principal: Principal = Depends(require_principal_roles(*_PRIVILEGED_ROLES)),
) -> dict:
    """Enable or release legal hold on a retention record."""
    try:
        return dpdp_retention_enforcer.set_legal_hold(record_id, payload.legal_hold)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{record_id}/holds")
def place_named_legal_hold(
    record_id: str,
    payload: NamedLegalHoldRequest,
    principal: Principal = Depends(require_principal_roles(*_PRIVILEGED_ROLES)),
) -> dict:
    """Place a named evidentiary legal hold blocking cryptographic erasure."""
    try:
        return dpdp_retention_enforcer.place_legal_hold(
            record_id=record_id,
            hold_id=payload.hold_id,
            reason=payload.reason,
            actor_id=_actor(principal),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/review")
def review_retention_records(
    principal: Principal = Depends(require_principal_roles(*_PRIVILEGED_ROLES)),
) -> dict:
    """Preview expired records and legal-hold exclusions without deleting data."""
    preview = dpdp_retention_enforcer.sweep(
        dry_run=True,
        actor_id=_actor(principal),
    )
    return {
        "review_required": preview["candidate_count"],
        "expired_records": preview["candidates"],
        "legal_hold_blocked_count": len(preview["skipped_legal_hold"]),
        "legal_hold_blocked_records": preview["skipped_legal_hold"],
        "dry_run": True,
    }

@router.post("/sweep")
def run_retention_sweep(
    payload: SweepRequest,
    principal: Principal = Depends(require_principal_roles(*_PRIVILEGED_ROLES)),
) -> dict:
    """Dry-run or execute cryptographic erasure for expired non-held records."""
    return dpdp_retention_enforcer.sweep(
        dry_run=payload.dry_run, actor_id=_actor(principal)
    )


@router.get("/verify/{record_id}")
def verify_erasure_status(
    record_id: str,
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
) -> dict:
    """Verify zero live DEK material remains and return the immutable zero-PII tombstone."""
    try:
        return dpdp_retention_enforcer.verify_erasure(record_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/report")
def retention_compliance_report(
    warning_days: int = Query(default=7, ge=0, le=365),
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
) -> dict:
    """Return an auditable overview of upcoming and expired retention records."""
    return dpdp_retention_enforcer.get_compliance_report(
        warning_days=warning_days
    )


@router.get("/tombstones")
def list_erasure_tombstones(
    limit: int = Query(default=100, ge=1, le=500),
    principal: Principal = Depends(require_principal_roles(*_READ_ROLES)),
) -> dict:
    """Return zero-PII erasure tombstones for compliance audits."""
    return {"tombstones": dpdp_retention_enforcer.list_tombstones(limit=limit)}

