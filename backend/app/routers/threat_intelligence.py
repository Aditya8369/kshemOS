"""Authenticated threat intelligence exchange APIs."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services import threat_intelligence as intelligence
from app.services.threat_intelligence import IndicatorSubmission

router = APIRouter(
    prefix="/api/threat-intelligence",
    tags=["Threat Intelligence"],
    dependencies=[Depends(require_principal_roles("admin"))],
)


class ImportRequest(BaseModel):
    feed: dict


class ReviewRequest(BaseModel):
    action: str
    ttl_seconds: int | None = Field(default=None, ge=60, le=31536000)


@router.post("/indicators")
def publish_indicator(
    payload: IndicatorSubmission,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return intelligence.publish_indicator(payload, "admin")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/indicators")
def list_indicators(status: str | None = None):
    try:
        return {"items": intelligence.list_indicators(status)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/export")
def export_indicators():
    return intelligence.export_indicators()


@router.post("/import")
def import_indicators(
    payload: ImportRequest,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return intelligence.import_indicators(payload.feed, "admin")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/indicators/{indicator_id}/review")
def review_indicator(
    indicator_id: str,
    payload: ReviewRequest,
    principal: Principal = Depends(get_current_principal),
):
    try:
        result = intelligence.review_indicator(
            indicator_id,
            payload.action,
            actor=getattr(principal, "user_id", "administrator"),
            ttl_seconds=payload.ttl_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail="Indicator not found")

    return result


@router.get("/indicators/{indicator_id}/history")
def indicator_history(indicator_id: str):
    result = intelligence.get_lifecycle_history(indicator_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Indicator not found")
    return {"indicator_id": indicator_id, "history": result}


@router.get("/sync/status")
def sync_status():
    return intelligence.synchronization_status()
