"""API router for deterministic offline CRDT batch sync reconciled to canonical incidents."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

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
def sync_crdt_batch(payload: CRDTBatchRequest) -> dict:
    """Idempotently apply, reconcile into persisted incidents, and broadcast offline mutations."""
    return incident_event_bridge.reconcile_crdt_batch([op.model_dump() for op in payload.operations])
