from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.rat_coercion_detector import evaluate_unified_rat_coercion
from app.services.rat_heuristics import evaluate_rat_session_risk

router = APIRouter(prefix="/api/rat-shield", tags=["Remote Access & Screen-Share Shield"])


class UnifiedRatCoercionRequest(BaseModel):
    transcript: str = Field(default="", max_length=4000)
    active_url: str = Field(default="", max_length=500)
    detected_packages: list[str] = Field(default_factory=list)
    screen_share_active: bool = False
    banking_session_active: bool = False
    active_phone_call: bool = False
    accessibility_granted: bool = False


class RatSessionCheckRequest(BaseModel):
    call_transcript: str = Field(default="", max_length=4000)
    active_phone_call: bool = Field(default=False)
    screen_share_prompt_visible: bool = Field(default=False)
    banking_app_open: bool = Field(default=False)
    remote_app_installed: bool = Field(default=False)
    accessibility_granted: bool = Field(default=False)


@router.post("/evaluate")
def evaluate_rat_session(body: RatSessionCheckRequest):
    return evaluate_rat_session_risk(
        call_transcript=body.call_transcript,
        active_phone_call=body.active_phone_call,
        screen_share_prompt_visible=body.screen_share_prompt_visible,
        banking_app_open=body.banking_app_open,
        remote_app_installed=body.remote_app_installed,
        accessibility_granted=body.accessibility_granted,
    )


@router.post("/evaluate-unified")
def evaluate_unified_rat_session(body: UnifiedRatCoercionRequest):
    return evaluate_unified_rat_coercion(**body.model_dump())