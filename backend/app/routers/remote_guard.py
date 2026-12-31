"""API router for browser extension screen-share & remote-access guard."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.rat_coercion_detector import evaluate_unified_rat_coercion
from app.services.remote_tool_signatures import evaluate_remote_risk

router = APIRouter(prefix="/api/remote-guard", tags=["remote-guard"])


class UnifiedRemoteGuardRequest(BaseModel):
    transcript: str = Field(default="", max_length=4000)
    active_url: str = Field(default="", max_length=500)
    detected_packages: list[str] = Field(default_factory=list)
    screen_share_active: bool = False
    banking_session_active: bool = False
    active_phone_call: bool = False
    accessibility_granted: bool = False


class RemoteGuardRequest(BaseModel):
    active_url: str = Field(..., min_length=1)
    screen_share_active: bool = False
    detected_processes_or_downloads: list[str] = Field(default_factory=list)


@router.post("/evaluate")
def evaluate_remote_guard(payload: RemoteGuardRequest) -> dict:
    """Evaluate active tab, screen-share state, and remote-access tool signatures."""
    return evaluate_remote_risk(
        active_url=payload.active_url,
        screen_share_active=payload.screen_share_active,
        detected_processes_or_downloads=payload.detected_processes_or_downloads,
    )


@router.post("/evaluate-unified")
def evaluate_unified_remote_guard(payload: UnifiedRemoteGuardRequest) -> dict:
    """Unified RAT/screen-share coercion check across browser URL, packages, and call context."""
    return evaluate_unified_rat_coercion(**payload.model_dump())
