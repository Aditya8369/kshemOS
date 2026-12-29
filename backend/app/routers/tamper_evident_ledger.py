"""Read/write API router for tamper-evident security event ledger and checkpoints."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.custody_ledger_diagnostics import (
    diagnose_sequence_integrity,
    diff_ledger_snapshots,
)
from app.services.tamper_evident_ledger import tamper_evident_ledger

router = APIRouter(prefix="/api/ledger", tags=["Tamper-Evident Security Ledger"])


class SequenceDiagnosticsRequest(BaseModel):
    entries: list[dict] = Field(default_factory=list)


class SnapshotDiffRequest(BaseModel):
    before_entries: list[dict] = Field(default_factory=list)
    after_entries: list[dict] = Field(default_factory=list)


class AppendLedgerEventRequest(BaseModel):
    event_id: str = Field(..., min_length=3, max_length=128)
    partition_key: str = Field(..., min_length=2, max_length=64)
    actor: str = Field(..., min_length=2, max_length=64)
    event_type: str = Field(..., min_length=2, max_length=64)
    occurred_at: str = Field(..., min_length=10, max_length=64)
    payload: dict = Field(default_factory=dict)
    schema_version: str = Field(default="1.0", max_length=16)


@router.post("/events")
def append_ledger_event(body: AppendLedgerEventRequest, x_tenant_id: str = Header(...)):
    try:
        return tamper_evident_ledger.append_event(tenant_id=x_tenant_id, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/events")
def list_ledger_events(
    partition_key: str,
    offset: int = 0,
    limit: int = 50,
    x_tenant_id: str = Header(...),
):
    return tamper_evident_ledger.list_entries(
        tenant_id=x_tenant_id,
        partition_key=partition_key,
        offset=max(0, offset),
        limit=min(200, max(1, limit)),
    )


@router.post("/checkpoints")
def create_ledger_checkpoint(partition_key: str, x_tenant_id: str = Header(...)):
    try:
        return tamper_evident_ledger.create_checkpoint(tenant_id=x_tenant_id, partition_key=partition_key)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/checkpoints")
def list_ledger_checkpoints(partition_key: str, x_tenant_id: str = Header(...)):
    return {"checkpoints": tamper_evident_ledger.list_checkpoints(tenant_id=x_tenant_id, partition_key=partition_key)}


@router.get("/verify")
def verify_ledger_partition(
    partition_key: str,
    start_seq: int = 1,
    end_seq: int | None = None,
    x_tenant_id: str = Header(...),
):
    return tamper_evident_ledger.verify_partition(
        tenant_id=x_tenant_id,
        partition_key=partition_key,
        start_seq=start_seq,
        end_seq=end_seq,
    )


@router.post("/diagnostics/sequence-gaps")
def diagnose_ledger_sequence_gaps(body: SequenceDiagnosticsRequest):
    """Scan custody entries for sequence gaps, duplicates, ordering issues, and timestamp regressions."""
    try:
        return diagnose_sequence_integrity(body.entries)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/snapshots/diff")
def diff_custody_ledger_snapshots(body: SnapshotDiffRequest):
    """Deterministically compare two custody ledger snapshots for additions, deletions, or tampering."""
    try:
        return diff_ledger_snapshots(body.before_entries, body.after_entries)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
