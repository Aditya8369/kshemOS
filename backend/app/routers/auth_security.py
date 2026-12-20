"""API router for credentialed short-lived JWT issuance, verification, JTI revocation, and rate checks."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.security import (
    ROLE_RANKS,
    Principal,
    bearer_scheme,
    get_current_principal,
)
from app.services.jwt_auth_ratelimit import (
    AuthConfigError,
    AuthTokenError,
    jwt_auth_service,
    rate_limiter,
)

router = APIRouter(prefix="/api/auth", tags=["auth-security"])

_BOOTSTRAP_MAX_SKEW_SECONDS = 300


class TokenIssueRequest(BaseModel):
    subject: str = Field(..., min_length=1)
    role: str = Field(..., min_length=1)
    jurisdictions: list[str] = Field(default_factory=list)
    case_ids: list[str] = Field(default_factory=list)
    ttl_seconds: Optional[int] = Field(default=None, ge=1, le=86400)


class TokenVerifyRequest(BaseModel):
    token: str = Field(..., min_length=10)


class TokenRevokeRequest(BaseModel):
    jti: str = Field(..., min_length=1)
    expires_at: float
    subject: Optional[str] = None


def _verify_bootstrap_signature(
    payload: TokenIssueRequest,
    timestamp_hdr: str | None,
    signature_hdr: str | None,
) -> bool:
    secret = os.getenv("KSHEMOS_AUTH_BOOTSTRAP_SECRET", "").strip()
    if not secret or not timestamp_hdr or not signature_hdr:
        return False
    try:
        ts = float(timestamp_hdr)
    except ValueError:
        return False
    if abs(time.time() - ts) > _BOOTSTRAP_MAX_SKEW_SECONDS:
        return False
    canonical = f"{timestamp_hdr}:{payload.subject.strip()}:{payload.role.strip()}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_hdr.strip().lower(), expected.lower())


def _authorize_token_issuer(
    payload: TokenIssueRequest,
    credentials: HTTPAuthorizationCredentials | None,
    x_bootstrap_timestamp: str | None,
    x_bootstrap_signature: str | None,
) -> Principal:
    if payload.role not in ROLE_RANKS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported role")

    # Path 1: Authenticated bearer caller (upstream static token, officer token, or existing JWT)
    if credentials is not None:
        caller = get_current_principal(credentials)
        caller_rank = ROLE_RANKS.get(caller.role, -1)
        requested_rank = ROLE_RANKS[payload.role]

        if caller.role != "admin":
            # Prevent privilege escalation across roles, subjects, jurisdictions, or cases
            if requested_rank > caller_rank:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot mint a token exceeding caller role privilege",
                )
            caller_is_issuer_role = caller.role in {"supervisor", "commander", "command_officer"}
            if not caller_is_issuer_role and payload.subject.strip() != caller.subject:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Caller can only refresh tokens for its own subject",
                )
            allowed_jurisdictions = set(caller.jurisdictions) | set(caller.regions)
            if payload.jurisdictions and "*" not in allowed_jurisdictions:
                if not set(payload.jurisdictions).issubset(allowed_jurisdictions):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Requested jurisdictions exceed caller scope",
                    )
            if caller.case_ids and payload.case_ids:
                if not set(payload.case_ids).issubset(caller.case_ids):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Requested case_ids exceed caller scope",
                    )
            elif not caller.case_ids and not caller_is_issuer_role and payload.case_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Caller cannot assign case scopes",
                )
        return caller

    # Path 2: Signed HMAC bootstrap exchange (service-to-service / IdP bridge)
    if _verify_bootstrap_signature(payload, x_bootstrap_timestamp, x_bootstrap_signature):
        return Principal(
            subject=payload.subject.strip(),
            role=payload.role,
            jurisdictions=frozenset(payload.jurisdictions),
            case_ids=frozenset(payload.case_ids),
            auth_method="bootstrap_hmac",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authenticated credential or valid bootstrap signature required to issue JWT",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.post("/token")
def issue_jwt(
    payload: TokenIssueRequest,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_bootstrap_timestamp: str | None = Header(default=None, alias="X-Bootstrap-Timestamp"),
    x_bootstrap_signature: str | None = Header(default=None, alias="X-Bootstrap-Signature"),
) -> dict:
    """Issue a short-lived signed JWT after caller verification and scope attenuation."""
    caller = _authorize_token_issuer(
        payload,
        credentials,
        x_bootstrap_timestamp,
        x_bootstrap_signature,
    )
    allowed, remaining, retry_after = rate_limiter.check(f"issue:{caller.subject}")
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Token issuance rate limit exceeded",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )

    try:
        token = jwt_auth_service.issue_token(
            subject=payload.subject.strip(),
            role=payload.role,
            jurisdictions=payload.jurisdictions,
            case_ids=payload.case_ids,
            ttl_seconds=payload.ttl_seconds,
        )
    except AuthConfigError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except AuthTokenError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return {"access_token": token, "token_type": "bearer"}


@router.post("/verify")
def verify_jwt(payload: TokenVerifyRequest, response: Response) -> dict:
    """Verify JWT signature, expiry, kid, JTI revocation, and per-subject rate limit."""
    try:
        claims = jwt_auth_service.verify_token(payload.token)
    except AuthConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AuthTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    allowed, remaining, retry_after = rate_limiter.check(claims["sub"])
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )
    return {"valid": True, "claims": claims}


@router.post("/revoke")
def revoke_jwt(
    payload: TokenRevokeRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Revoke a token JTI until its natural expiration (admin/supervisor or owning subject)."""
    privileged = principal.role in {"admin", "supervisor", "commander", "command_officer"}
    if not privileged:
        if payload.subject and payload.subject.strip() != principal.subject:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot revoke tokens belonging to another subject",
            )
        if principal.jti and payload.jti != principal.jti:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Non-privileged callers may only revoke their own active JTI",
            )

    jwt_auth_service.revocation_store.revoke(
        payload.jti,
        payload.expires_at,
        revoked_by=principal.officer_id or principal.subject,
    )
    return {
        "revoked": True,
        "jti": payload.jti,
        "revoked_by": principal.officer_id or principal.subject,
    }
