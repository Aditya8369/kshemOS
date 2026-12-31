from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.vkyc_bypass_auditor import (
    VKYC_COMPLIANCE_CHECKLIST,
    audit_vkyc_session,
)

router = APIRouter(prefix="/api/vkyc", tags=["V-KYC Bypass Auditor"])


class VkycAuditRequest(BaseModel):
    session_id: str = Field(default="VKYC-2026-001", max_length=64)
    camera_device_label: str = Field(default="", max_length=200)
    user_agent: str = Field(default="", max_length=400)
    declared_pin_code: str = Field(default="", max_length=12)
    ip_city_state: str = Field(default="", max_length=120)
    gps_country: str = Field(default="IN", max_length=8)
    ip_to_gps_distance_km: float = Field(default=0.0, ge=0.0, le=20000.0)
    vpn_or_proxy_detected: bool = Field(default=False)
    frame_drop_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    frame_drop_regularity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    av_sync_drift_ms: float = Field(default=0.0, ge=-5000.0, le=5000.0)
    liveness_challenge_passed: bool = Field(default=True)
    screen_share_or_mirror_active: bool = Field(default=False)


@router.get("/checklist")
def get_vkyc_compliance_checklist():
    return {"checklist": VKYC_COMPLIANCE_CHECKLIST}


@router.post("/audit")
def audit_vkyc_endpoint(body: VkycAuditRequest):
    try:
        return audit_vkyc_session(
            session_id=body.session_id,
            camera_device_label=body.camera_device_label,
            user_agent=body.user_agent,
            declared_pin_code=body.declared_pin_code,
            ip_city_state=body.ip_city_state,
            gps_country=body.gps_country,
            ip_to_gps_distance_km=body.ip_to_gps_distance_km,
            vpn_or_proxy_detected=body.vpn_or_proxy_detected,
            frame_drop_pct=body.frame_drop_pct,
            frame_drop_regularity_score=body.frame_drop_regularity_score,
            av_sync_drift_ms=body.av_sync_drift_ms,
            liveness_challenge_passed=body.liveness_challenge_passed,
            screen_share_or_mirror_active=body.screen_share_or_mirror_active,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc