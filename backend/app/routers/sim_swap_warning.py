"""API router for SIM-Swap & Account Takeover Early Warning Center (/api/sim-swap-warning)."""

from __future__ import annotations

import os
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services import audit
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.sim_swap_warning_service import (
    get_account_security_overview,
    ingest_security_event,
    list_user_alerts,
    list_user_events,
    run_analysis_and_correlate,
    update_alert_status,
)

router = APIRouter(prefix="/api/sim-swap-warning", tags=["SIM-Swap & ATO Early Warning"])

warning_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("SIM_SWAP_RATE_LIMIT_MAX", "60")),
    window_seconds=int(os.getenv("SIM_SWAP_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = warning_rate_limiter.check(f"simswap:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class SecurityEventCreateRequest(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=64)
    event_source: str = Field(default="user_portal", max_length=80)
    timestamp: Optional[str] = Field(default=None, max_length=64)
    verification_status: Literal["user_reported", "application_generated", "verified_external"] = "user_reported"
    metadata: dict[str, Any] = Field(default_factory=dict)
    external_ref: Optional[str] = Field(default=None, max_length=120)
    investigation_id: Optional[str] = Field(default=None, max_length=80)


class AnalyzeRequest(BaseModel):
    correlation_window_minutes: int = Field(default=120, ge=5, le=1440)
    failure_threshold: int = Field(default=3, ge=2, le=20)


class AlertUpdateRequest(BaseModel):
    status: Optional[Literal["new", "acknowledged", "under_investigation", "resolved", "dismissed"]] = None
    investigation_id: Optional[str] = Field(default=None, max_length=80)


@router.post("/events", status_code=status.HTTP_201_CREATED)
def ingest_event(
    payload: SecurityEventCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Ingest a validated security or user-reported SIM-related event."""
    _enforce_rate_limit(principal)
    try:
        ev = ingest_security_event(
            principal.subject,
            event_type=payload.event_type,
            event_source=payload.event_source,
            timestamp=payload.timestamp,
            verification_status=payload.verification_status,
            metadata=payload.metadata,
            external_ref=payload.external_ref,
            investigation_id=payload.investigation_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ev


@router.get("/events")
def list_events(
    event_type: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Retrieve chronological security events / timeline for the authenticated user."""
    _enforce_rate_limit(principal)
    items = list_user_events(principal.subject, event_type=event_type, category=category)
    return {"items": items, "total": len(items)}


@router.post("/analyze")
def analyze_and_correlate(
    payload: AnalyzeRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Run anomaly detection and multi-event correlation, generating deduplicated alerts."""
    _enforce_rate_limit(principal)
    return run_analysis_and_correlate(
        principal.subject,
        correlation_window_minutes=payload.correlation_window_minutes,
        failure_threshold=payload.failure_threshold,
    )


@router.get("/alerts")
def get_alerts(principal: Principal = Depends(get_current_principal)) -> dict:
    """List early-warning alerts for the authenticated user."""
    _enforce_rate_limit(principal)
    items = list_user_alerts(principal.subject)
    return {"items": items, "total": len(items)}


@router.patch("/alerts/{alert_id}")
def patch_alert(
    alert_id: str,
    payload: AlertUpdateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Update status or attach an investigation reference to an owned alert."""
    _enforce_rate_limit(principal)
    alert = update_alert_status(
        alert_id,
        principal.subject,
        status=payload.status,
        investigation_id=payload.investigation_id,
    )
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    audit.record_event(
        actor_id=principal.subject,
        actor_role=principal.role,
        action="sim_swap_alert_updated",
        resource_type="sim_swap_alert",
        resource_id=alert_id,
        outcome="success",
        metadata={"status": alert["status"]},
    )
    return alert


@router.get("/overview")
def get_overview(principal: Principal = Depends(get_current_principal)) -> dict:
    """Retrieve account security overview and real dashboard statistics."""
    _enforce_rate_limit(principal)
    return get_account_security_overview(principal.subject)
