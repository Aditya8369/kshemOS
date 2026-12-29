"""API router for Digital Emergency Preparedness Planner (/api/preparedness)."""

from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.preparedness_calibration import evaluate_calibrated_preparedness
from app.services.preparedness_service import (
    compute_readiness_and_dashboard,
    create_asset,
    delete_asset,
    export_preparedness_plan,
    get_plan_with_progress,
    list_assets,
    list_plans_with_progress,
    record_review,
    update_asset,
    update_plan_progress,
)

router = APIRouter(prefix="/api/preparedness", tags=["Emergency Preparedness Planner"])

preparedness_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("PREPAREDNESS_RATE_LIMIT_MAX", "60")),
    window_seconds=int(os.getenv("PREPAREDNESS_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = preparedness_rate_limiter.check(f"prep:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class PlanProgressRequest(BaseModel):
    completed_item_ids: Optional[list[str]] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class ReviewCreateRequest(BaseModel):
    notes: str = Field(default="", max_length=500)


class CalibratedEvaluationRequest(BaseModel):
    responses: dict[str, Any] = Field(default_factory=dict)


@router.post("/evaluate-calibrated")
def post_calibrated_evaluation(
    payload: CalibratedEvaluationRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    try:
        return evaluate_calibrated_preparedness(payload.responses)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("/dashboard")
def get_dashboard(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    return compute_readiness_and_dashboard(principal.subject)


@router.get("/readiness")
def get_readiness(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    return compute_readiness_and_dashboard(principal.subject)


@router.get("/assets")
def get_assets(
    category: str = Query(default="", max_length=40),
    q: str = Query(default="", max_length=120),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    items = list_assets(principal.subject, category=category, q=q)
    return {"items": items, "total": len(items)}


@router.post("/assets", status_code=status.HTTP_201_CREATED)
def post_asset(
    payload: dict[str, Any],
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    try:
        return create_asset(principal.subject, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.put("/assets/{asset_id}")
def put_asset(
    asset_id: str,
    payload: dict[str, Any],
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    try:
        updated = update_asset(principal.subject, asset_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return updated


@router.delete("/assets/{asset_id}")
def remove_asset(
    asset_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    if not delete_asset(principal.subject, asset_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")
    return {"deleted": True, "asset_id": asset_id}


@router.get("/plans")
def get_plans(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    items = list_plans_with_progress(principal.subject)
    return {"items": items, "total": len(items)}


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    plan = get_plan_with_progress(principal.subject, plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    return plan


@router.put("/plans/{plan_id}/progress")
def put_plan_progress(
    plan_id: str,
    payload: PlanProgressRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    plan = update_plan_progress(
        principal.subject,
        plan_id,
        completed_item_ids=payload.completed_item_ids,
        notes=payload.notes,
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    return plan


@router.post("/reviews", status_code=status.HTTP_201_CREATED)
def post_review(
    payload: ReviewCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    return record_review(principal.subject, notes=payload.notes)


@router.get("/export")
def export_plan(principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    return export_preparedness_plan(principal.subject)
