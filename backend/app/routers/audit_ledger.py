"""API router for transactional persistent audit ledger & checkpoint verification."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.audit_ledger_db import PersistentAuditLedger

router = APIRouter(prefix="/api/audit-ledger", tags=["audit-ledger"])
_ledger = PersistentAuditLedger()


class AuditAppendRequest(BaseModel):
    actor_id: str = Field(..., min_length=1)
    actor_role: str = Field(..., min_length=1)
    action: str = Field(..., min_length=1)
    resource_type: str = Field(..., min_length=1)
    outcome: str = Field(default="success")
    metadata: dict = Field(default_factory=dict)


@router.post("/events")
def append_audit_event(payload: AuditAppendRequest) -> dict:
    """Append a redacted, hash-chained audit event to the persistent ledger."""
    return _ledger.append_event(**payload.model_dump())


@router.get("/verify")
def verify_audit_ledger(from_sequence_id: int = 1) -> dict:
    """Verify monotonic hash-chain integrity from a sequence boundary."""
    return _ledger.verify_chain(from_sequence_id=from_sequence_id)


@router.get("/checkpoints")
def get_audit_checkpoints() -> dict:
    """List signed HMAC checkpoints."""
    return {"checkpoints": _ledger.list_checkpoints()}
