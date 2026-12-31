from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.child_safety_triage import (
    IMMEDIATE_SAFETY_STEPS,
    SUPPORT_RESOURCES,
    triage_child_safety_case,
)

router = APIRouter(prefix="/api/child-safety", tags=["Privacy-Preserving Child Safety Triage"])


class ChildSafetyTriageRequest(BaseModel):
    incident_category: str = Field(default="sextortion", max_length=40)
    platform_name: str = Field(default="", max_length=100)
    minor_age_group: str = Field(default="13-17", max_length=24)
    minor_name: str = Field(default="", max_length=100)
    reporter_role: str = Field(default="parent_or_guardian", max_length=40)
    offending_urls: list[str] | str = Field(default_factory=list)
    offender_handles: list[str] | str = Field(default_factory=list)
    demanded_amount_inr: float = Field(default=0.0, ge=0.0)
    incident_description: str = Field(default="", max_length=4000)
    explicit_media_present: bool = Field(default=False)


@router.get("/resources")
def get_child_safety_resources():
    return {
        "immediate_steps": IMMEDIATE_SAFETY_STEPS,
        "support_resources": SUPPORT_RESOURCES,
    }


@router.post("/triage")
def triage_child_safety_endpoint(body: ChildSafetyTriageRequest):
    try:
        return triage_child_safety_case(
            incident_category=body.incident_category,
            platform_name=body.platform_name,
            minor_age_group=body.minor_age_group,
            minor_name=body.minor_name,
            reporter_role=body.reporter_role,
            offending_urls=body.offending_urls,
            offender_handles=body.offender_handles,
            demanded_amount_inr=body.demanded_amount_inr,
            incident_description=body.incident_description,
            explicit_media_present=body.explicit_media_present,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc