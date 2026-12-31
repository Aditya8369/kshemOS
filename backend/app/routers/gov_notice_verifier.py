"""API router for Government Notice Authenticity & Legal Obligation Verifier (/api/gov-notice-verifier)."""

from __future__ import annotations

import os
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.security import Principal, get_current_principal
from app.services.gov_notice_verifier_service import (
    MAX_NOTICE_BYTES,
    analyze_government_notice,
    delete_notice_record,
    get_notice_record,
    list_notice_history,
    update_obligation_status,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/gov-notice-verifier", tags=["Government Notice Verifier"])

gnv_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("GOV_NOTICE_RATE_LIMIT_MAX", "20")),
    window_seconds=int(os.getenv("GOV_NOTICE_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = gnv_rate_limiter.check(f"gnv:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class ObligationStatusRequest(BaseModel):
    status: Literal["pending", "in_progress", "completed", "disputed"]


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
async def analyze_notice(
    file: UploadFile = File(...),
    notice_text: str = Form(default=""),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    raw_bytes = await file.read(MAX_NOTICE_BYTES + 1)
    try:
        return analyze_government_notice(
            principal.subject,
            filename=file.filename or "",
            raw_bytes=raw_bytes,
            notice_text=notice_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/history")
def get_history(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    items = list_notice_history(principal.subject)
    return {"items": items, "total": len(items)}


@router.get("/{notice_id}")
def get_detail(notice_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_notice_record(notice_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Notice record not found")
    return rec


@router.patch("/{notice_id}/obligations/{obligation_id}")
def patch_obligation(
    notice_id: str,
    obligation_id: str,
    payload: ObligationStatusRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    try:
        rec = update_obligation_status(notice_id, obligation_id, principal.subject, payload.status)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Obligation not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not rec:
        raise HTTPException(status_code=404, detail="Notice record not found")
    return rec


@router.get("/{notice_id}/report")
def get_report(notice_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    rec = get_notice_record(notice_id, principal.subject)
    if not rec:
        raise HTTPException(status_code=404, detail="Notice record not found")
    return {
        "report_type": "government_notice_verification_report",
        "notice_id": rec["notice_id"],
        "filename": rec["filename"],
        "sha256": rec["sha256"],
        "vault_artifact_id": rec["vault_artifact_id"],
        "risk_score": rec["risk_score"],
        "risk_level": rec["risk_level"],
        "authority_verification": rec["authority_verification"],
        "findings": rec["findings"],
        "legal_references": rec["legal_references"],
        "obligations": rec["obligations"],
        "disclaimer": rec["disclaimer"],
        "analyzed_at": rec["analyzed_at"],
    }


@router.delete("/{notice_id}")
def delete_notice(notice_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    if not delete_notice_record(notice_id, principal.subject):
        raise HTTPException(status_code=404, detail="Notice record not found")
    return {"deleted": True, "notice_id": notice_id}
