"""API router for Cybercrime Victim Recovery Journey & Action Tracker (/api/recovery)."""

from __future__ import annotations

import os
import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from app.security import Principal, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.recovery_engine import (
    ACTION_CATEGORIES,
    INCIDENT_CATEGORIES,
    RECOVERY_SAFETY_DISCLAIMER,
    validate_incident_category,
)
from app.services.recovery_store import (
    add_recovery_note,
    create_recovery_journey,
    delete_user_recovery_journey,
    get_user_recovery_journey,
    list_user_recovery_journeys,
    update_recovery_action_status,
    update_recovery_journey_details,
)

router = APIRouter(prefix="/api/recovery", tags=["Victim Recovery Journey"])

recovery_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("RECOVERY_RATE_LIMIT_MAX", "60")),
    window_seconds=int(os.getenv("RECOVERY_RATE_LIMIT_WINDOW", "60")),
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = recovery_rate_limiter.check(f"recovery:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for recovery tracker. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _validate_optional_date(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not _DATE_RE.match(cleaned):
        raise ValueError("Date must be in YYYY-MM-DD format.")
    return cleaned


class RecoveryJourneyCreateRequest(BaseModel):
    incident_category: str = Field(..., min_length=1, max_length=64)
    incident_date: Optional[str] = Field(default=None, max_length=32)
    financial_loss_occurred: bool = False
    account_or_device_compromised: bool = False
    official_complaint_submitted: bool = False
    complaint_reference_number: Optional[str] = Field(default=None, max_length=120)
    follow_up_date: Optional[str] = Field(default=None, max_length=32)
    summary_note: Optional[str] = Field(default=None, max_length=500)

    @field_validator("incident_category")
    @classmethod
    def check_category(cls, v: str) -> str:
        return validate_incident_category(v)

    @field_validator("incident_date", "follow_up_date")
    @classmethod
    def check_dates(cls, v: Optional[str]) -> Optional[str]:
        return _validate_optional_date(v)


class RecoveryJourneyUpdateRequest(BaseModel):
    official_complaint_submitted: Optional[bool] = None
    complaint_reference_number: Optional[str] = Field(default=None, max_length=120)
    follow_up_date: Optional[str] = Field(default=None, max_length=32)
    summary_note: Optional[str] = Field(default=None, max_length=500)
    status: Optional[Literal["active", "completed"]] = None

    @field_validator("follow_up_date")
    @classmethod
    def check_follow_up_date(cls, v: Optional[str]) -> Optional[str]:
        return _validate_optional_date(v)


class RecoveryActionStatusRequest(BaseModel):
    status: Literal["pending", "in_progress", "completed"]


class RecoveryNoteCreateRequest(BaseModel):
    note_text: str = Field(..., min_length=1, max_length=1000)
    follow_up_date: Optional[str] = Field(default=None, max_length=32)

    @field_validator("note_text")
    @classmethod
    def check_note_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Follow-up note cannot be empty.")
        return cleaned

    @field_validator("follow_up_date")
    @classmethod
    def check_follow_up_date(cls, v: Optional[str]) -> Optional[str]:
        return _validate_optional_date(v)


@router.get("/categories")
def list_recovery_categories() -> dict:
    """Return supported cybercrime incident categories, action groups, and safety disclaimer."""
    return {
        "incident_categories": list(INCIDENT_CATEGORIES.values()),
        "action_categories": ACTION_CATEGORIES,
        "safety_disclaimer": RECOVERY_SAFETY_DISCLAIMER,
    }


@router.post("/journeys", status_code=status.HTTP_201_CREATED)
def create_journey(
    payload: RecoveryJourneyCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Create a personalized cybercrime recovery journey for the authenticated user."""
    _enforce_rate_limit(principal)
    return create_recovery_journey(
        principal.subject,
        incident_category=payload.incident_category,
        incident_date=payload.incident_date,
        financial_loss_occurred=payload.financial_loss_occurred,
        account_or_device_compromised=payload.account_or_device_compromised,
        official_complaint_submitted=payload.official_complaint_submitted,
        complaint_reference_number=(payload.complaint_reference_number or "").strip() or None,
        follow_up_date=payload.follow_up_date,
        summary_note=(payload.summary_note or "").strip() or None,
    )


@router.get("/journeys")
def list_journeys(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """List all recovery journeys owned by the authenticated user."""
    _enforce_rate_limit(principal)
    journeys = list_user_recovery_journeys(principal.subject)
    return {"items": journeys, "total": len(journeys)}


@router.get("/journeys/{journey_id}")
def get_journey(
    journey_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Retrieve a specific recovery journey owned by the authenticated user."""
    _enforce_rate_limit(principal)
    journey = get_user_recovery_journey(journey_id, principal.subject)
    if journey is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery journey not found",
        )
    return journey


@router.patch("/journeys/{journey_id}")
def patch_journey(
    journey_id: str,
    payload: RecoveryJourneyUpdateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Update complaint reference, follow-up date, or summary details on an owned journey."""
    _enforce_rate_limit(principal)
    updates = payload.model_dump(exclude_unset=True)
    if "complaint_reference_number" in updates and updates["complaint_reference_number"] is not None:
        updates["complaint_reference_number"] = updates["complaint_reference_number"].strip() or None
    if "summary_note" in updates and updates["summary_note"] is not None:
        updates["summary_note"] = updates["summary_note"].strip() or None

    journey = update_recovery_journey_details(journey_id, principal.subject, updates)
    if journey is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery journey not found",
        )
    return journey


@router.patch("/journeys/{journey_id}/actions/{action_id}")
def patch_action_status(
    journey_id: str,
    action_id: str,
    payload: RecoveryActionStatusRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Update an action's status (pending, in_progress, completed) and recalculate progress."""
    _enforce_rate_limit(principal)
    try:
        journey = update_recovery_action_status(
            journey_id,
            action_id,
            principal.subject,
            payload.status,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery action not found",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if journey is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery journey not found",
        )
    return journey


@router.post("/journeys/{journey_id}/notes", status_code=status.HTTP_201_CREATED)
def post_recovery_note(
    journey_id: str,
    payload: RecoveryNoteCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Add a follow-up note to an owned recovery journey."""
    _enforce_rate_limit(principal)
    journey = add_recovery_note(
        journey_id,
        principal.subject,
        note_text=payload.note_text,
        follow_up_date=payload.follow_up_date,
    )
    if journey is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery journey not found",
        )
    return journey


@router.delete("/journeys/{journey_id}")
def delete_journey(
    journey_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Delete a recovery journey owned by the authenticated user."""
    _enforce_rate_limit(principal)
    deleted = delete_user_recovery_journey(journey_id, principal.subject)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recovery journey not found",
        )
    return {"deleted": True, "journey_id": journey_id}
