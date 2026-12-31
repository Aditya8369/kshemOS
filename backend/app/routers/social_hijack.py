from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.social_hijack_wizard import (
    PLATFORM_RECOVERY_PLAYBOOKS,
    build_social_hijack_plan,
)

router = APIRouter(prefix="/api/social-hijack", tags=["Social Account Hijack Recovery Wizard"])


class SocialHijackPlanRequest(BaseModel):
    platform: str = Field(default="whatsapp", max_length=32)
    victim_name: str = Field(default="", max_length=100)
    hijacked_handle: str = Field(..., min_length=2, max_length=120)
    scammer_vpa: str = Field(default="", max_length=120)
    demanded_amount_inr: float = Field(default=0.0, ge=0.0)
    contacts_lost_money: bool = Field(default=False)
    discovered_at: str = Field(default="", max_length=64)
    incident_notes: str = Field(default="", max_length=2000)


@router.get("/playbooks")
def list_recovery_playbooks():
    return {
        "platforms": PLATFORM_RECOVERY_PLAYBOOKS,
    }


@router.post("/plan")
def create_social_hijack_plan_endpoint(body: SocialHijackPlanRequest):
    try:
        return build_social_hijack_plan(
            platform=body.platform,
            victim_name=body.victim_name,
            hijacked_handle=body.hijacked_handle,
            scammer_vpa=body.scammer_vpa,
            demanded_amount_inr=body.demanded_amount_inr,
            contacts_lost_money=body.contacts_lost_money,
            discovered_at=body.discovered_at,
            incident_notes=body.incident_notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc