"""API router for deterministic offline CRDT batch sync reconciled to canonical incidents."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services import incident_event_bridge
from app.services.crdt_sync_engine import crdt_sync_engine

router = APIRouter(prefix="/api/incidents", tags=["crdt-sync"])


class CRDTOperation(BaseModel):
    operation_id: str = Field(..., min_length=1)
    incident_id: str = Field(..., min_length=1)
    actor_id: str = Field(..., min_length=1)
    node_id: str | None = None
    lamport_clock: int = Field(..., ge=0)
    fields: dict = Field(default_factory=dict)
    tombstone: bool = False
    deleted_at_ms: int | None = None


class CRDTBatchRequest(BaseModel):
    operations: list[CRDTOperation] = Field(default_factory=list)


class TombstoneCompactRequest(BaseModel):
    retention_horizon_ms: int = Field(default=7 * 86_400_000, ge=0)
    now_ms: int | None = None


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


@router.post("/crdt-sync/compact")
def compact_crdt_tombstones(
    payload: TombstoneCompactRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Compact expired CRDT tombstones while preserving anti-resurrection watermarks."""
    try:
        return crdt_sync_engine.compact_tombstones(
            retention_horizon_ms=payload.retention_horizon_ms,
            now_ms=payload.now_ms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc