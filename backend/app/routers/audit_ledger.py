"""API router for transactional persistent audit ledger & checkpoint verification."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.security import Principal, get_current_principal, require_principal_roles
from app.services import audit_ledger_db

router = APIRouter(prefix="/api/audit-ledger", tags=["audit-ledger"])


class MerkleProofVerifyRequest(BaseModel):
    leaf_hash: str = Field(..., min_length=64, max_length=64)
    proof: list[dict[str, str]] = Field(default_factory=list)
    merkle_root: str = Field(..., min_length=64, max_length=64)

    @field_validator("leaf_hash", "merkle_root")
    @classmethod
    def validate_hash(cls, value: str) -> str:
        if not all(char in "0123456789abcdef" for char in value):
            raise ValueError("Hash must be a lowercase hexadecimal SHA-256 digest")
        return value

    @field_validator("proof")
    @classmethod
    def validate_proof(cls, value: list[dict[str, str]]) -> list[dict[str, str]]:
        for step in value:
            if set(step) != {"position", "hash"}:
                raise ValueError("Each proof step must contain position and hash")

            if step["position"] not in {"left", "right"}:
                raise ValueError("Invalid Merkle proof position")

            digest = step["hash"]
            if len(digest) != 64 or not all(
                char in "0123456789abcdef" for char in digest
            ):
                raise ValueError("Invalid Merkle proof hash")

        return value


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
    from_sequence_id: int = Query(default=1, ge=1),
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


@router.get("/checkpoints/verify")
def verify_audit_checkpoint_range(
    from_sequence_id: int = Query(default=1, ge=1),
    to_sequence_id: int | None = Query(default=None, ge=1),
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin", "officer", "responder")
    ),
) -> JSONResponse:
    """Deterministically verify a sequence range and return its Merkle root or diagnostics."""
    try:
        result = audit_ledger_db.persistent_audit_ledger.verify_checkpoint_range(
            from_sequence_id=from_sequence_id,
            to_sequence_id=to_sequence_id,
        )
    except ValueError as exc:
        return JSONResponse(
            status_code=422,
            content={"code": "invalid_range", "detail": str(exc)},
        )

    if not result["valid"]:
        return JSONResponse(
            status_code=409,
            content={
                "code": "chain_corruption_detected",
                "detail": f"Audit chain integrity failure at sequence {result['broken_at_sequence']}",
                "broken_at_sequence": result["broken_at_sequence"],
                "reason": result["reason"],
                "verification": result,
            },
        )
    return JSONResponse(status_code=200, content=result)


@router.get("/events/{event_id}/merkle-proof")
def export_event_merkle_proof(
    event_id: str,
    from_sequence_id: int = Query(default=1, ge=1),
    to_sequence_id: int | None = Query(default=None, ge=1),
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin", "officer", "responder")
    ),
) -> JSONResponse:
    """Export a compact Merkle inclusion proof for a specific audit ledger entry ID."""
    try:
        proof_bundle = audit_ledger_db.persistent_audit_ledger.export_merkle_proof(
            event_id=event_id,
            from_sequence_id=from_sequence_id,
            to_sequence_id=to_sequence_id,
        )
    except LookupError as exc:
        return JSONResponse(
            status_code=404,
            content={"code": "entry_not_found", "detail": str(exc)},
        )
    except ValueError as exc:
        return JSONResponse(
            status_code=422,
            content={"code": "invalid_range", "detail": str(exc)},
        )
    except audit_ledger_db.AuditChainCorruptionError as exc:
        return JSONResponse(
            status_code=409,
            content={
                "code": "chain_corruption_detected",
                "detail": str(exc),
                "broken_at_sequence": exc.broken_at_sequence,
                "reason": exc.reason,
                "verification": exc.diagnostics,
            },
        )
    return JSONResponse(status_code=200, content=proof_bundle)


@router.post("/merkle-proof/verify")
def verify_exported_merkle_proof(
    payload: MerkleProofVerifyRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Independently verify a Merkle inclusion proof against an expected root hash."""
    valid = audit_ledger_db.verify_merkle_proof(
        leaf_hash=payload.leaf_hash,
        proof=payload.proof,
        expected_root=payload.merkle_root,
    )
    return {
        "valid": valid,
        "leaf_hash": payload.leaf_hash,
        "merkle_root": payload.merkle_root,
        "proof_length": len(payload.proof),
    }
