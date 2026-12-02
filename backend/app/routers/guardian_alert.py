from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.guardian_notifier import (
    list_guardians,
    list_sos_alerts,
    register_guardian,
    remove_guardian,
    trigger_silent_sos,
)

router = APIRouter(prefix="/api/guardian", tags=["Suraksha Circle Guardian SOS"])


class GuardianCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    relation: str = Field(default="Family", max_length=60)
    phone: str = Field(..., min_length=6, max_length=32)
    channel: str = Field(default="SMS + WhatsApp", max_length=40)
    citizen_id: str = Field(default="default", max_length=64)


class GuardianItem(BaseModel):
    guardian_id: str
    name: str
    relation: str
    phone: str
    channel: str


class SilentSosRequest(BaseModel):
    scam_score: int = Field(default=85, ge=0, le=100)
    caller_claims: str = Field(..., min_length=1, max_length=240)
    caller_number: str | None = Field(default=None, max_length=40)
    region: str = Field(default="National", max_length=80)
    notes: str | None = Field(default=None, max_length=500)
    citizen_id: str = Field(default="default", max_length=64)


@router.get("/contacts", response_model=list[GuardianItem])
def get_guardian_contacts(citizen_id: str = "default"):
    return list_guardians(citizen_id=citizen_id)


@router.post("/contacts", response_model=GuardianItem)
def add_guardian_contact(body: GuardianCreateRequest):
    try:
        return register_guardian(
            name=body.name,
            relation=body.relation,
            phone=body.phone,
            channel=body.channel,
            citizen_id=body.citizen_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/contacts/{guardian_id}")
def delete_guardian_contact(guardian_id: str, citizen_id: str = "default"):
    deleted = remove_guardian(guardian_id=guardian_id, citizen_id=citizen_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Guardian not found")
    return {"deleted": True, "guardian_id": guardian_id}


@router.post("/sos")
def dispatch_silent_sos(body: SilentSosRequest):
    return trigger_silent_sos(
        scam_score=body.scam_score,
        caller_claims=body.caller_claims,
        caller_number=body.caller_number,
        region=body.region,
        notes=body.notes,
        citizen_id=body.citizen_id,
    )


@router.get("/alerts")
def get_recent_sos_alerts(limit: int = 25):
    return {"alerts": list_sos_alerts(limit=limit)}