"""API router for Cyberbullying & Digital Extortion Response Center (/api/cyberbullying)."""

from __future__ import annotations

import os
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, field_validator

from app.security import Principal, get_current_principal
from app.services.cyberbullying_service import (
    CYBERBULLYING_CATEGORIES,
    MAX_EVIDENCE_BYTES,
    EvidenceValidationError,
    classify_abuse_text,
    generate_complaint_draft,
    get_safety_guidance,
    validate_category,
    validate_evidence_file,
)
from app.services.cyberbullying_store import (
    add_incident_to_case,
    attach_evidence_to_case,
    create_cyberbullying_case,
    delete_user_case,
    get_user_case,
    list_user_cases,
    update_user_case,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/cyberbullying", tags=["Cyberbullying & Extortion Response"])

cyberbullying_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("CYBERBULLYING_RATE_LIMIT_MAX", "40")),
    window_seconds=int(os.getenv("CYBERBULLYING_RATE_LIMIT_WINDOW", "60")),
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = cyberbullying_rate_limiter.check(f"cb:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _validate_date(val: Optional[str]) -> Optional[str]:
    if val is None or not val.strip():
        return None
    cleaned = val.strip()
    if not _DATE_RE.match(cleaned):
        raise ValueError("Date must be in YYYY-MM-DD format.")
    return cleaned


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(..., min_length=1, max_length=64)
    platform: str = Field(..., min_length=1, max_length=80)
    incident_date: Optional[str] = Field(default=None, max_length=32)
    account_handle: Optional[str] = Field(default=None, max_length=160)
    description: str = Field(..., min_length=5, max_length=4000)

    @field_validator("category")
    @classmethod
    def check_cat(cls, v: str) -> str:
        return validate_category(v)

    @field_validator("incident_date")
    @classmethod
    def check_date(cls, v: Optional[str]) -> Optional[str]:
        return _validate_date(v)


class CaseUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=200)
    status: Optional[Literal["active", "archived"]] = None


class IncidentAddRequest(BaseModel):
    category: str = Field(..., min_length=1, max_length=64)
    platform: str = Field(..., min_length=1, max_length=80)
    incident_date: Optional[str] = Field(default=None, max_length=32)
    account_handle: Optional[str] = Field(default=None, max_length=160)
    description: str = Field(..., min_length=5, max_length=4000)

    @field_validator("category")
    @classmethod
    def check_cat(cls, v: str) -> str:
        return validate_category(v)

    @field_validator("incident_date")
    @classmethod
    def check_date(cls, v: Optional[str]) -> Optional[str]:
        return _validate_date(v)


class ClassifyRequest(BaseModel):
    description: str = Field(..., min_length=5, max_length=4000)


class ComplaintDraftRequest(BaseModel):
    complainant_name: str = Field(default="", max_length=120)
    complainant_phone: str = Field(default="", max_length=32)
    actions_taken: str = Field(default="", max_length=1000)


@router.get("/categories")
def list_categories() -> dict:
    """Return supported cyberbullying/extortion categories and safety guidance."""
    return {
        "categories": list(CYBERBULLYING_CATEGORIES.values()),
        "guidance_by_category": {
            cat_id: get_safety_guidance(cat_id) for cat_id in CYBERBULLYING_CATEGORIES
        },
    }


@router.post("/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    payload: CaseCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Create a cyberbullying/extortion case with an initial incident and linked recovery journey."""
    _enforce_rate_limit(principal)
    return create_cyberbullying_case(
        principal.subject,
        title=payload.title.strip(),
        category=payload.category,
        platform=payload.platform.strip(),
        description=payload.description.strip(),
        incident_date=payload.incident_date,
        account_handle=(payload.account_handle or "").strip() or None,
    )


@router.get("/cases")
def list_cases(principal: Principal = Depends(get_current_principal)) -> dict:
    """List all cyberbullying/extortion cases owned by the authenticated user."""
    _enforce_rate_limit(principal)
    items = list_user_cases(principal.subject)
    return {"items": items, "total": len(items)}


@router.get("/cases/{case_id}")
def get_case(case_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    """Retrieve a specific owned case with chronological incidents, evidence, and recovery progress."""
    _enforce_rate_limit(principal)
    case_data = get_user_case(case_id, principal.subject)
    if case_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case_data


@router.patch("/cases/{case_id}")
def patch_case(
    case_id: str,
    payload: CaseUpdateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Update title or archive/reopen an owned case."""
    _enforce_rate_limit(principal)
    updates = payload.model_dump(exclude_unset=True)
    case_data = update_user_case(case_id, principal.subject, updates)
    if case_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case_data


@router.delete("/cases/{case_id}")
def delete_case(case_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    """Delete an owned cyberbullying/extortion case."""
    _enforce_rate_limit(principal)
    if not delete_user_case(case_id, principal.subject):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return {"deleted": True, "case_id": case_id}


@router.post("/cases/{case_id}/incidents", status_code=status.HTTP_201_CREATED)
def add_incident(
    case_id: str,
    payload: IncidentAddRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Add a related incident to an owned case."""
    _enforce_rate_limit(principal)
    case_data = add_incident_to_case(
        case_id,
        principal.subject,
        category=payload.category,
        platform=payload.platform.strip(),
        description=payload.description.strip(),
        incident_date=payload.incident_date,
        account_handle=(payload.account_handle or "").strip() or None,
    )
    if case_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case_data


@router.post("/cases/{case_id}/evidence", status_code=status.HTTP_201_CREATED)
async def add_evidence(
    case_id: str,
    evidence_type: str = Form(default="screenshot", max_length=40),
    incident_id: str = Form(default="", max_length=64),
    source_url: str = Form(default="", max_length=500),
    notes: str = Form(default="", max_length=500),
    file: UploadFile | None = File(default=None),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Attach a validated evidence file or URL record to an owned case via the Digital Evidence Vault."""
    _enforce_rate_limit(principal)

    if file is not None and file.filename:
        raw_bytes = await file.read(MAX_EVIDENCE_BYTES + 1)
        try:
            safe_name, mime_type = validate_evidence_file(file.filename, raw_bytes)
        except EvidenceValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    elif source_url.strip():
        safe_name = "url-reference.txt"
        mime_type = "text/plain"
        raw_bytes = f"URL Reference: {source_url.strip()}\nNotes: {notes.strip()}".encode("utf-8")
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide an evidence file or a source URL/profile link.",
        )

    case_data = attach_evidence_to_case(
        case_id,
        principal.subject,
        filename=safe_name,
        content_bytes=raw_bytes,
        mime_type=mime_type,
        evidence_type=evidence_type.strip() or "screenshot",
        incident_id=incident_id.strip() or None,
        source_url=source_url.strip() or None,
        notes=notes.strip() or None,
    )
    if case_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case_data


@router.post("/cases/{case_id}/classify")
def classify_case_text(
    case_id: str,
    payload: ClassifyRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Run AI-assisted abuse classification on an owned case's incident text."""
    _enforce_rate_limit(principal)
    if get_user_case(case_id, principal.subject) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    try:
        return classify_abuse_text(payload.description)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/cases/{case_id}/complaint-draft")
def build_complaint_draft(
    case_id: str,
    payload: ComplaintDraftRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Generate an editable complaint draft from an owned case's timeline and evidence."""
    _enforce_rate_limit(principal)
    case_data = get_user_case(case_id, principal.subject)
    if case_data is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return generate_complaint_draft(
        case_data,
        complainant_name=payload.complainant_name,
        complainant_phone=payload.complainant_phone,
        actions_taken=payload.actions_taken,
    )
