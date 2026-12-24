"""API router for Official Identity & Contact Authenticity Verifier (/api/identity-verifier)."""

from __future__ import annotations

import os
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.security import Principal, bearer_scheme, get_current_principal
from app.services import audit
from app.services.identity_verifier_service import (
    add_registry_record,
    get_registry_record,
    get_verification_history,
    list_registry_records,
    update_registry_record,
    verify_identifier,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/identity-verifier", tags=["Official Identity Verifier"])

verifier_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("IDENTITY_VERIFIER_RATE_LIMIT_MAX", "40")),
    window_seconds=int(os.getenv("IDENTITY_VERIFIER_RATE_LIMIT_WINDOW", "60")),
)

_ADMIN_ROLES = {"admin", "supervisor", "commander", "command_officer"}


def _enforce_rate_limit(request: Request, principal: Principal | None) -> None:
    if principal is not None and principal.subject:
        key = f"idv:user:{principal.subject}"
    else:
        host = request.client.host if request.client and request.client.host else "unknown"
        key = f"idv:ip:{host}"
    allowed, _, retry_after = verifier_rate_limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal | None:
    if credentials is None:
        return None
    return get_current_principal(credentials)


def _require_registry_admin(principal: Principal = Depends(get_current_principal)) -> Principal:
    if principal.role not in _ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role is required to modify the trusted identity registry.",
        )
    return principal


class VerifyRequest(BaseModel):
    identifier_type: Literal["domain", "email", "phone", "upi", "organization"]
    value: str = Field(..., min_length=1, max_length=300)


class RegistryCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="general", max_length=64)
    official_domains: list[str] = Field(default_factory=list)
    official_email_domains: list[str] = Field(default_factory=list)
    verified_emails: list[str] = Field(default_factory=list)
    official_phones: list[str] = Field(default_factory=list)
    verified_upi_ids: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=1000)
    sources: list[str] = Field(default_factory=list)
    verification_method: str = Field(default="admin_verified", max_length=80)
    last_verified_at: Optional[str] = Field(default=None, max_length=32)
    status: Literal["verified", "expired", "disputed"] = "verified"


class RegistryUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    category: Optional[str] = Field(default=None, max_length=64)
    official_domains: Optional[list[str]] = None
    official_email_domains: Optional[list[str]] = None
    verified_emails: Optional[list[str]] = None
    official_phones: Optional[list[str]] = None
    verified_upi_ids: Optional[list[str]] = None
    description: Optional[str] = Field(default=None, max_length=1000)
    sources: Optional[list[str]] = None
    verification_method: Optional[str] = Field(default=None, max_length=80)
    last_verified_at: Optional[str] = Field(default=None, max_length=32)
    status: Optional[Literal["verified", "expired", "disputed"]] = None


@router.post("/verify")
def verify_contact(
    payload: VerifyRequest,
    request: Request,
    principal: Principal | None = Depends(_optional_principal),
) -> dict:
    """Verify a domain, email, phone, UPI ID, or organization name against the trusted registry."""
    _enforce_rate_limit(request, principal)
    try:
        return verify_identifier(
            payload.identifier_type,
            payload.value,
            user_subject=principal.subject if principal else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/registry")
def search_registry(
    q: str = Query(default="", max_length=120),
    category: str = Query(default="", max_length=64),
    status_filter: str = Query(default="", alias="status", max_length=32),
) -> dict:
    """Search and filter the trusted official identity registry."""
    items = list_registry_records(query=q, category=category, status=status_filter)
    return {"items": items, "total": len(items)}


@router.get("/registry/{org_id}")
def get_organization(org_id: str) -> dict:
    """Retrieve a single trusted organization record and its version history."""
    rec = get_registry_record(org_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization record not found")
    return rec


@router.post("/registry", status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: RegistryCreateRequest,
    admin: Principal = Depends(_require_registry_admin),
) -> dict:
    """Add a verified organization record to the trusted registry (admin only)."""
    try:
        rec = add_registry_record(payload.model_dump(), actor=admin.subject)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    audit.record_event(
        actor_id=admin.subject,
        actor_role=admin.role,
        action="identity_registry_created",
        resource_type="identity_registry",
        resource_id=rec["org_id"],
        outcome="success",
        metadata={"name": rec["name"]},
    )
    return rec


@router.patch("/registry/{org_id}")
def patch_organization(
    org_id: str,
    payload: RegistryUpdateRequest,
    admin: Principal = Depends(_require_registry_admin),
) -> dict:
    """Update a trusted organization record and preserve version history (admin only)."""
    rec = update_registry_record(org_id, payload.model_dump(exclude_unset=True), actor=admin.subject)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization record not found")
    audit.record_event(
        actor_id=admin.subject,
        actor_role=admin.role,
        action="identity_registry_updated",
        resource_type="identity_registry",
        resource_id=org_id,
        outcome="success",
        metadata={"version": rec["version"], "status": rec["status"]},
    )
    return rec


@router.get("/history")
def get_history(principal: Principal = Depends(get_current_principal)) -> dict:
    """Retrieve verification history and real dashboard stats for the authenticated user."""
    return get_verification_history(principal.subject)
