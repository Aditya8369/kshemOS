"""Authenticated threat intelligence exchange APIs."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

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


@router.post("/indicators")
def publish_indicator(
    payload: IndicatorSubmission,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return intelligence.publish_indicator(
            payload, "admin"
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/indicators")
def list_indicators():
    return {"items": intelligence.list_indicators()}


@router.post("/export")
def export_indicators():
    return intelligence.export_indicators()


@router.post("/import")
def import_indicators(
    payload: ImportRequest,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return intelligence.import_indicators(
            payload.feed, "admin"
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/indicators/{indicator_id}/review")
def review_indicator(indicator_id: str, payload: ReviewRequest):
    try:
        result = intelligence.review_indicator(indicator_id, payload.action)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail="Indicator not found")

    return result


@router.get("/sync/status")
def sync_status():
    return intelligence.synchronization_status()

