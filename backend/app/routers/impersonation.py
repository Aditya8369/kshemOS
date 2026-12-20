"""API router for Cross-Platform Digital Identity Impersonation Tracker (/api/impersonation)."""

from __future__ import annotations

import os
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.cyberbullying_service import (
    MAX_EVIDENCE_BYTES,
    EvidenceValidationError,
    validate_evidence_file,
)
from app.services.impersonation_service import (
    PLATFORM_REPORTING_GUIDANCE,
    analyze_profile_similarity,
    generate_investigation_report,
    identify_platform_from_url,
)
from app.services.impersonation_store import (
    add_profile_to_case,
    attach_impersonation_evidence,
    create_impersonation_case,
    delete_impersonation_case,
    get_impersonation_case,
    list_impersonation_cases,
    update_impersonation_case,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.url_ssrf_redirect import UrlValidationError

router = APIRouter(prefix="/api/impersonation", tags=["Identity Impersonation Tracker"])

impersonation_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("IMPERSONATION_RATE_LIMIT_MAX", "40")),
    window_seconds=int(os.getenv("IMPERSONATION_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = impersonation_rate_limiter.check(f"imp:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class ProfileAnalyzeRequest(BaseModel):
    profile_url: str = Field(..., min_length=1, max_length=500)
    reference_username: str = Field(default="", max_length=160)
    reference_display_name: str = Field(default="", max_length=160)
    reference_bio: str = Field(default="", max_length=1000)
    suspect_username: str = Field(default="", max_length=160)
    suspect_display_name: str = Field(default="", max_length=160)
    suspect_bio: str = Field(default="", max_length=1000)


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    reference_display_name: Optional[str] = Field(default=None, max_length=160)
    reference_username: Optional[str] = Field(default=None, max_length=160)
    reference_bio: Optional[str] = Field(default=None, max_length=1000)
    notes: Optional[str] = Field(default=None, max_length=2000)


class CaseUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    status: Optional[
        Literal[
            "new",
            "under_investigation",
            "evidence_collected",
            "reported_to_platform",
            "resolved",
            "closed",
        ]
    ] = None
    platform_report_reference: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=2000)


class ProfileAddRequest(BaseModel):
    profile_url: str = Field(..., min_length=1, max_length=500)
    username: Optional[str] = Field(default=None, max_length=160)
    display_name: Optional[str] = Field(default=None, max_length=160)
    bio: Optional[str] = Field(default=None, max_length=1000)
    access_status: Literal["public", "private", "deleted", "unavailable"] = "public"


@router.get("/platforms")
def list_platforms() -> dict:
    """Return supported social platforms and official impersonation reporting guidance."""
    return {"platforms": list(PLATFORM_REPORTING_GUIDANCE.values())}


@router.post("/analyze")
def analyze_profile_endpoint(payload: ProfileAnalyzeRequest) -> dict:
    """Identify social platform from URL and run similarity analysis without scraping."""
    try:
        plat = identify_platform_from_url(payload.profile_url)
    except UrlValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    suspect_user = payload.suspect_username or plat["extracted_handle"] or ""
    similarity = analyze_profile_similarity(
        reference_username=payload.reference_username,
        reference_display_name=payload.reference_display_name,
        reference_bio=payload.reference_bio,
        suspect_username=suspect_user,
        suspect_display_name=payload.suspect_display_name,
        suspect_bio=payload.suspect_bio,
        profile_url=plat["normalized_url"],
    )
    guidance = PLATFORM_REPORTING_GUIDANCE.get(plat["platform"], PLATFORM_REPORTING_GUIDANCE["other"])
    return {
        "platform_info": plat,
        "similarity": similarity,
        "reporting_guidance": guidance,
    }


@router.post("/cases", status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseCreateRequest, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    return create_impersonation_case(
        principal.subject,
        title=payload.title.strip(),
        reference_display_name=(payload.reference_display_name or "").strip() or None,
        reference_username=(payload.reference_username or "").strip() or None,
        reference_bio=(payload.reference_bio or "").strip() or None,
        notes=(payload.notes or "").strip() or None,
    )


@router.get("/cases")
def list_cases(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    items = list_impersonation_cases(principal.subject)
    return {"items": items, "total": len(items)}


@router.get("/cases/{case_id}")
def get_case(case_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    data = get_impersonation_case(case_id, principal.subject)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return data


@router.patch("/cases/{case_id}")
def patch_case(
    case_id: str,
    payload: CaseUpdateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    updates = payload.model_dump(exclude_unset=True)
    data = update_impersonation_case(case_id, principal.subject, updates)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return data


@router.delete("/cases/{case_id}")
def delete_case(case_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    if not delete_impersonation_case(case_id, principal.subject):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return {"deleted": True, "case_id": case_id}


@router.post("/cases/{case_id}/profiles", status_code=status.HTTP_201_CREATED)
def add_profile(
    case_id: str,
    payload: ProfileAddRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    try:
        data = add_profile_to_case(
            case_id,
            principal.subject,
            profile_url=payload.profile_url,
            username=payload.username,
            display_name=payload.display_name,
            bio=payload.bio,
            access_status=payload.access_status,
        )
    except UrlValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return data


@router.post("/cases/{case_id}/evidence", status_code=status.HTTP_201_CREATED)
async def add_evidence(
    case_id: str,
    evidence_type: str = Form(default="screenshot", max_length=40),
    profile_id: str = Form(default="", max_length=64),
    source_url: str = Form(default="", max_length=500),
    notes: str = Form(default="", max_length=500),
    file: UploadFile | None = File(default=None),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    if file is not None and file.filename:
        raw_bytes = await file.read(MAX_EVIDENCE_BYTES + 1)
        try:
            safe_name, mime_type = validate_evidence_file(file.filename, raw_bytes)
        except EvidenceValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    elif source_url.strip():
        safe_name = "profile-url-reference.txt"
        mime_type = "text/plain"
        raw_bytes = f"URL: {source_url.strip()}\nNotes: {notes.strip()}".encode("utf-8")
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide a file or source URL.")

    data = attach_impersonation_evidence(
        case_id,
        principal.subject,
        filename=safe_name,
        content_bytes=raw_bytes,
        mime_type=mime_type,
        evidence_type=evidence_type.strip() or "screenshot",
        profile_id=profile_id.strip() or None,
        source_url=source_url.strip() or None,
        notes=notes.strip() or None,
    )
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return data


@router.get("/cases/{case_id}/report")
def get_report(case_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    data = get_impersonation_case(case_id, principal.subject)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return generate_investigation_report(data)
