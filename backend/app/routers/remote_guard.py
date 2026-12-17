"""API router for browser extension screen-share & remote-access guard."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.remote_tool_signatures import evaluate_remote_risk

router = APIRouter(prefix="/api/remote-guard", tags=["remote-guard"])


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
