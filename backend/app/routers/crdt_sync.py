"""API router for deterministic offline CRDT batch sync reconciled to canonical incidents."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services import incident_event_bridge

router = APIRouter(prefix="/api/incidents", tags=["crdt-sync"])


class CRDTOperation(BaseModel):
    operation_id: str = Field(..., min_length=1)
    incident_id: str = Field(..., min_length=1)
    actor_id: str = Field(..., min_length=1)
    lamport_clock: int = Field(..., ge=0)
    fields: dict = Field(default_factory=dict)


class CRDTBatchRequest(BaseModel):
    operations: list[CRDTOperation] = Field(default_factory=list)


@router.post("/crdt-sync")
def sync_crdt_batch(
    payload: CRDTBatchRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Idempotently apply, reconcile into persisted incidents, and broadcast offline mutations under caller principal attribution."""
    verified_actor = principal.officer_id or principal.subject
    ops = []
    for op in payload.operations:
        item = op.model_dump()
        if principal.role != "admin":
            item["actor_id"] = verified_actor
        ops.append(item)
    return incident_event_bridge.reconcile_crdt_batch(ops)