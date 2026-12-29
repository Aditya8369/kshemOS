"""API router for Multimedia Manipulation & Context Verification Engine (/api/multimedia-verification)."""

from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.multimedia_verification_service import (
    MAX_MEDIA_BYTES,
    delete_media_record,
    get_media_record,
    list_media_history,
    run_multimedia_analysis,
    upload_media_evidence,
)

router = APIRouter(prefix="/api/multimedia-verification", tags=["Multimedia Verification"])

mv_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("MULTIMEDIA_RATE_LIMIT_MAX", "20")),
    window_seconds=int(os.getenv("MULTIMEDIA_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = mv_rate_limiter.check(f"mmedia:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class AnalyzeContextRequest(BaseModel):
    incident_timestamp: Optional[str] = Field(default=None, max_length=64)
    gps: Optional[dict[str, float]] = None
    distance_tolerance_km: float = Field(default=10.0, gt=0, le=500)


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_evidence(
    file: UploadFile = File(...),
    incident_id: str = Form(default="", max_length=80),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    raw_bytes = await file.read(MAX_MEDIA_BYTES + 1)
    try:
        return upload_media_evidence(
            principal.subject,
            filename=file.filename or "",
            raw_bytes=raw_bytes,
            incident_id=incident_id.strip() or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{evidence_id}/analyze")
def analyze_evidence(
    evidence_id: str,
    payload: AnalyzeContextRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    rec = run_multimedia_analysis(
        evidence_id,
        principal.subject,
        context=payload.model_dump(exclude_none=True),
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return rec


@router.get("/history")
def get_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    items = list_media_history(principal.subject)
    return {"items": items[offset : offset + limit], "total": len(items), "limit": limit, "offset": offset}


@router.get("/{evidence_id}")
def get_detail(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return rec


@router.get("/{evidence_id}/status")
def get_status(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {"evidence_id": rec["evidence_id"], "status": rec["status"], "analyzed_at": rec["analyzed_at"]}


@router.get("/{evidence_id}/metadata")
def get_metadata(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {"evidence_id": rec["evidence_id"], "metadata": rec["metadata"]}


@router.get("/{evidence_id}/findings")
def get_findings(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {"evidence_id": rec["evidence_id"], "findings": rec["findings"], "risk_assessment": rec["risk_assessment"]}


@router.get("/{evidence_id}/context")
def get_context(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {"evidence_id": rec["evidence_id"], "context_verification": rec["context_verification"]}


@router.get("/{evidence_id}/report")
def get_report(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_media_record(evidence_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {
        "report_type": "multimedia_manipulation_context_report",
        "evidence_id": rec["evidence_id"],
        "filename": rec["filename"],
        "sha256": rec["sha256"],
        "vault_artifact_id": rec["vault_artifact_id"],
        "metadata": rec["metadata"],
        "findings": rec["findings"],
        "context_verification": rec["context_verification"],
        "risk_assessment": rec["risk_assessment"],
        "analyzed_at": rec["analyzed_at"],
    }


@router.delete("/{evidence_id}")
def delete_evidence(evidence_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    if not delete_media_record(evidence_id, principal.subject):
        raise HTTPException(status_code=404, detail="Evidence record not found")
    return {"deleted": True, "evidence_id": evidence_id}
