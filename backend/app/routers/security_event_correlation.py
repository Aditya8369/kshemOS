from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, require_principal_roles
from app.services import security_event_correlation as correlation
from app.services.security_event_correlation import SecurityEventCreate

router = APIRouter(
    prefix="/api/security-events",
    tags=["Security Event Correlation"],
    dependencies=[Depends(require_principal_roles("admin"))],
)


class CampaignReview(BaseModel):
    action: Literal["confirm", "dismiss"]
    notes: str = Field(default="", max_length=500)


@router.post("", status_code=201)
def ingest(
    payload: SecurityEventCreate,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return correlation.ingest_event(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/campaigns")
def campaigns():
    return {"campaigns": correlation.list_campaigns()}


@router.post("/campaigns/{campaign_id}/review")
def review(
    campaign_id: str,
    payload: CampaignReview,
    principal: Principal = Depends(get_current_principal),
):
    try:
        result = correlation.review_campaign(
            campaign_id,
            payload.action,
            principal.subject,
            payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    return result


@router.get("/audit")
def audit():
    return {"history": correlation.audit_history()}
