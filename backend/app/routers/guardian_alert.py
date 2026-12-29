from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.guardian_notifier import (
    list_guardians,
    list_sos_alerts,
    provider_configured,
    register_guardian,
    remove_guardian,
    trigger_silent_sos,
    update_alert_deliveries,
)
from app.security import Principal, get_current_principal

router = APIRouter(prefix="/api/guardian", tags=["Suraksha Circle Guardian SOS"])


def guardian_owner(principal: Principal = Depends(get_current_principal)) -> str:
    if principal.role != "citizen" or not principal.subject:
        raise HTTPException(403, "A citizen account is required")
    return principal.subject


class GuardianCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    relation: str = Field(default="Family", max_length=60)
    phone: str = Field(..., min_length=6, max_length=32)
    channel: str = Field(default="SMS + WhatsApp", max_length=40)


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


@router.get("/contacts", response_model=list[GuardianItem])
def get_guardian_contacts(citizen_id: str = Depends(guardian_owner)):
    return list_guardians(citizen_id=citizen_id)


@router.post("/contacts", response_model=GuardianItem)
def add_guardian_contact(body: GuardianCreateRequest, citizen_id: str = Depends(guardian_owner)):
    try:
        return register_guardian(
            name=body.name,
            relation=body.relation,
            phone=body.phone,
            channel=body.channel,
            citizen_id=citizen_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/contacts/{guardian_id}")
def delete_guardian_contact(guardian_id: str, citizen_id: str = Depends(guardian_owner)):
    deleted = remove_guardian(guardian_id=guardian_id, citizen_id=citizen_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Guardian not found")
    return {"deleted": True, "guardian_id": guardian_id}


@router.post("/sos")
def dispatch_silent_sos(body: SilentSosRequest, citizen_id: str = Depends(guardian_owner)):
    return trigger_silent_sos(
        scam_score=body.scam_score,
        caller_claims=body.caller_claims,
        caller_number=body.caller_number,
        region=body.region,
        notes=body.notes,
        citizen_id=citizen_id,
    )


@router.get("/alerts")
def get_recent_sos_alerts(limit: int = Query(25, ge=1, le=100), citizen_id: str = Depends(guardian_owner)):
    return {"alerts": list_sos_alerts(limit=limit, citizen_id=citizen_id)}


@router.get("/alerts/{alert_id}")
def refresh_alert(alert_id: str, citizen_id: str = Depends(guardian_owner)):
    try:
        return update_alert_deliveries(alert_id, citizen_id, retry=False)
    except KeyError as error:
        raise HTTPException(404, "SOS alert not found") from error


@router.post("/alerts/{alert_id}/retry")
def retry_alert(alert_id: str, citizen_id: str = Depends(guardian_owner)):
    if not provider_configured():
        raise HTTPException(503, "Guardian notification provider is unavailable")
    try:
        return update_alert_deliveries(alert_id, citizen_id, retry=True)
    except KeyError as error:
        raise HTTPException(404, "SOS alert not found") from error


@router.post("/notify")
def notify_guardian_emergency(payload: dict):
    """
    Dispatch a structured emergency alert to the citizen's masked family guardian
    on HIGH_RISK digital arrest or kill-switch activation.
    """
    from app.services.guardian_notifier import dispatch_guardian_emergency_alert

    return dispatch_guardian_emergency_alert(
        citizen_id=str(payload.get("citizen_id", "CITIZEN-SENIOR-01")),
        guardian_name=payload.get("guardian_name"),
        guardian_phone=payload.get("guardian_phone"),
        trigger_reason=str(payload.get("trigger_reason", "HIGH_RISK_DIGITAL_ARREST")),
        risk_level=str(payload.get("risk_level", "HIGH_RISK")),
    )
