"""API router for Scam Website & URL Reputation Checker (/api/url-check)."""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.security import Principal, bearer_scheme, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.url_analysis_store import (
    delete_user_url_analysis,
    get_user_url_analysis,
    list_user_url_analyses,
    save_url_analysis,
)
from app.services.url_phishing_engine import analyze_url
from app.services.url_ssrf_redirect import UrlValidationError

router = APIRouter(prefix="/api/url-check", tags=["URL Reputation Checker"])

url_check_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("URL_CHECK_RATE_LIMIT_MAX", "30")),
    window_seconds=int(os.getenv("URL_CHECK_RATE_LIMIT_WINDOW", "60")),
)


class UrlAnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048, description="HTTP or HTTPS URL to analyze")


def _enforce_rate_limit(request: Request, principal: Principal | None) -> None:
    if principal is not None and principal.subject:
        key = f"url_check:user:{principal.subject}"
    else:
        client_host = request.client.host if request.client and request.client.host else "unknown"
        key = f"url_check:ip:{client_host}"
    allowed, _, retry_after = url_check_rate_limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for URL analysis. Please try again later.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _optional_authenticated_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal | None:
    """Validate bearer token if supplied; allow unauthenticated public checks when omitted."""
    if credentials is None:
        return None
    return get_current_principal(credentials)


@router.post("/analyze")
def analyze_submitted_url(
    payload: UrlAnalyzeRequest,
    request: Request,
    principal: Principal | None = Depends(_optional_authenticated_principal),
) -> dict:
    """Analyze a submitted URL for phishing, lookalike domains, SSRF/redirects, and external reputation."""
    _enforce_rate_limit(request, principal)
    try:
        result = analyze_url(payload.url)
    except UrlValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if principal is not None and principal.subject:
        saved = save_url_analysis(principal.subject, result)
        return {
            **result,
            "analysis_id": saved["id"],
            "created_at": saved["created_at"],
            "saved_to_history": True,
        }

    return {
        **result,
        "analysis_id": None,
        "created_at": None,
        "saved_to_history": False,
    }


@router.get("/history")
def get_url_analysis_history(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Retrieve paginated URL analysis history owned by the authenticated user."""
    _enforce_rate_limit(request, principal)
    return list_user_url_analyses(
        principal.subject,
        limit=limit,
        offset=offset,
    )


@router.get("/history/{analysis_id}")
def get_url_analysis_detail(
    analysis_id: str,
    request: Request,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Retrieve a specific URL analysis record owned by the authenticated user."""
    _enforce_rate_limit(request, principal)
    record = get_user_url_analysis(analysis_id, principal.subject)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="URL analysis record not found",
        )
    # Never expose internal user_subject field unnecessarily if not needed, or keep clean response
    return {k: v for k, v in record.items() if k != "user_subject"}


@router.delete("/history/{analysis_id}")
def delete_url_analysis_entry(
    analysis_id: str,
    request: Request,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Delete a specific URL analysis record owned by the authenticated user."""
    _enforce_rate_limit(request, principal)
    deleted = delete_user_url_analysis(analysis_id, principal.subject)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="URL analysis record not found",
        )
    return {"deleted": True, "analysis_id": analysis_id}
