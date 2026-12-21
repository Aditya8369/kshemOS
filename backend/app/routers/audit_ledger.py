"""API router for transactional persistent audit ledger & checkpoint verification."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services import audit_ledger_db

router = APIRouter(prefix="/api/audit-ledger", tags=["audit-ledger"])


class AuditAppendRequest(BaseModel):
    actor_id: str | None = None
    actor_role: str | None = None
    action: str = Field(..., min_length=1)
    resource_type: str = Field(..., min_length=1)
    outcome: str = Field(default="success")
    metadata: dict = Field(default_factory=dict)


@router.post("/events")
def append_audit_event(
    payload: AuditAppendRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Append a redacted, hash-chained audit event attributed to the verified principal."""
    actor_id = principal.officer_id or principal.subject
    return audit_ledger_db.persistent_audit_ledger.append_event(
        actor_id=actor_id,
        actor_role=principal.role,
        action=payload.action,
        resource_type=payload.resource_type,
        outcome=payload.outcome,
        metadata=payload.metadata,
    )


@router.get("/verify")
def verify_audit_ledger(
    from_sequence_id: int = 1,
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin", "officer", "responder")
    ),
) -> dict:
    """Verify monotonic hash-chain integrity from a sequence boundary."""
    return audit_ledger_db.persistent_audit_ledger.verify_chain(from_sequence_id=from_sequence_id)


@router.get("/checkpoints")
def get_audit_checkpoints(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """List signed HMAC checkpoints."""
    return {"checkpoints": audit_ledger_db.persistent_audit_ledger.list_checkpoints()}


@router.get("/verify/report")
def verify_audit_integrity_report(
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> dict:
    """Run independent, read-only verification of audit events and checkpoints."""
    return audit_ledger_db.persistent_audit_ledger.verify_integrity_report()


@router.get("/verify/export")
def export_audit_integrity_report(
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> JSONResponse:
    """Export a signed-checkpoint and hash-chain verification report as JSON."""
    report = audit_ledger_db.persistent_audit_ledger.verify_integrity_report()
    return JSONResponse(
        content=report,
        headers={
            "Content-Disposition": 'attachment; filename="audit-integrity-report.json"'
        },
    )
