"""API router for Financial Fraud Money Flow Reconstruction (/api/money-flow)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.security import Principal, get_current_principal
from app.services import audit
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.money_flow_engine import (
    MAX_UPLOAD_BYTES,
    parse_transaction_dataset,
    reconstruct_money_flow,
)

router = APIRouter(prefix="/api/money-flow", tags=["Money Flow Reconstruction"])

money_flow_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("MONEY_FLOW_RATE_LIMIT_MAX", "30")),
    window_seconds=int(os.getenv("MONEY_FLOW_RATE_LIMIT_WINDOW", "60")),
)

_LOCK = Lock()
_DATASETS: dict[str, dict[str, Any]] = {}


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = money_flow_rate_limiter.check(f"mflow:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def clear_money_flow_datasets() -> None:
    with _LOCK:
        _DATASETS.clear()


@router.post("/datasets/preview")
async def preview_dataset(
    file: UploadFile = File(...),
    column_mapping_json: str = Form(default=""),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Validate, normalize, and preview a CSV or JSON transaction dataset before ingestion."""
    _enforce_rate_limit(principal)
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    mapping = None
    if column_mapping_json.strip():
        try:
            mapping = json.loads(column_mapping_json)
            if not isinstance(mapping, dict):
                raise ValueError("column_mapping_json must be a JSON object.")
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column mapping: {exc}") from exc

    try:
        parsed = parse_transaction_dataset(file.filename or "", raw_bytes, mapping)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "filename": os.path.basename(file.filename or "dataset"),
        "detected_headers": parsed["detected_headers"],
        "applied_mapping": parsed["applied_mapping"],
        "total_rows": parsed["total_rows"],
        "valid_count": parsed["valid_count"],
        "duplicate_count": parsed["duplicate_count"],
        "error_count": parsed["error_count"],
        "errors": parsed["errors"],
        "preview": parsed["transactions"][:10],
    }


@router.post("/datasets/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_dataset(
    case_id: str = Form(..., min_length=1, max_length=80),
    file: UploadFile = File(...),
    column_mapping_json: str = Form(default=""),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Confirm and ingest a validated CSV/JSON transaction dataset under an investigation case."""
    _enforce_rate_limit(principal)
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    mapping = None
    if column_mapping_json.strip():
        try:
            mapping = json.loads(column_mapping_json)
            if not isinstance(mapping, dict):
                raise ValueError("column_mapping_json must be a JSON object.")
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column mapping: {exc}") from exc

    try:
        parsed = parse_transaction_dataset(file.filename or "", raw_bytes, mapping)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if parsed["valid_count"] == 0:
        raise HTTPException(status_code=400, detail="Dataset contains no valid transactions to ingest.")

    dataset_id = f"mfds-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    record = {
        "dataset_id": dataset_id,
        "case_id": case_id.strip(),
        "owner_subject": principal.subject,
        "filename": os.path.basename(file.filename or "dataset"),
        "applied_mapping": parsed["applied_mapping"],
        "total_rows": parsed["total_rows"],
        "valid_count": parsed["valid_count"],
        "duplicate_count": parsed["duplicate_count"],
        "error_count": parsed["error_count"],
        "transactions": parsed["transactions"],
        "created_at": now,
    }
    with _LOCK:
        _DATASETS[dataset_id] = record

    audit.record_event(
        actor_id=principal.subject,
        actor_role=principal.role,
        action="money_flow_dataset_ingested",
        resource_type="money_flow_dataset",
        resource_id=dataset_id,
        outcome="success",
        metadata={"case_id": record["case_id"], "valid_count": record["valid_count"]},
    )

    return {
        "dataset_id": dataset_id,
        "case_id": record["case_id"],
        "filename": record["filename"],
        "valid_count": record["valid_count"],
        "duplicate_count": record["duplicate_count"],
        "error_count": record["error_count"],
        "created_at": now,
    }


def _get_owned_dataset(dataset_id: str, principal: Principal) -> dict[str, Any]:
    with _LOCK:
        ds = _DATASETS.get(dataset_id)
    if ds is None or ds["owner_subject"] != principal.subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found")
    return ds


@router.get("/datasets/{dataset_id}/reconstruct")
def reconstruct_dataset(
    dataset_id: str,
    rapid_window_minutes: int = Query(default=60, ge=1, le=1440),
    fan_in_min_sources: int = Query(default=3, ge=2, le=50),
    high_freq_min_txns: int = Query(default=5, ge=2, le=100),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    min_amount: Optional[float] = Query(default=None, ge=0),
    max_amount: Optional[float] = Query(default=None, ge=0),
    entity_query: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    transaction_type: Optional[str] = Query(default=None),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Reconstruct transaction graph, patterns, and chronological timeline for an owned dataset."""
    _enforce_rate_limit(principal)
    ds = _get_owned_dataset(dataset_id, principal)
    result = reconstruct_money_flow(
        ds["transactions"],
        rapid_window_minutes=rapid_window_minutes,
        fan_in_min_sources=fan_in_min_sources,
        high_freq_min_txns=high_freq_min_txns,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        entity_query=entity_query,
        status=status_filter,
        transaction_type=transaction_type,
    )
    return {
        "dataset_id": dataset_id,
        "case_id": ds["case_id"],
        "filename": ds["filename"],
        **result,
    }


@router.get("/datasets/{dataset_id}/report")
def export_dataset_report(
    dataset_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Generate a structured investigation report distinguishing observed transfers from indicators."""
    _enforce_rate_limit(principal)
    ds = _get_owned_dataset(dataset_id, principal)
    recon = reconstruct_money_flow(ds["transactions"])
    return {
        "report_type": "financial_fraud_money_flow_reconstruction",
        "case_id": ds["case_id"],
        "dataset_metadata": {
            "dataset_id": ds["dataset_id"],
            "filename": ds["filename"],
            "valid_count": ds["valid_count"],
            "duplicate_count": ds["duplicate_count"],
            "error_count": ds["error_count"],
            "ingested_at": ds["created_at"],
        },
        "summary": recon["summary"],
        "entities": recon["graph"]["nodes"],
        "suspicious_patterns": recon["patterns"],
        "timeline": recon["timeline"],
        "methodology_and_limitations": recon["methodology_note"],
    }
