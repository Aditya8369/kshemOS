from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.betting_funnel_analyzer import analyze_betting_funnel

router = APIRouter(prefix="/api/betting-funnel", tags=["Offshore Betting Funnel Analyzer"])


class BettingFunnelAnalyzeRequest(BaseModel):
    app_name: str = Field(default="Unnamed Offshore Betting App", max_length=120)
    raw_funnel_text: str = Field(default="", max_length=8000)
    deposit_vpas: list[str] = Field(default_factory=list, max_length=50)
    telegram_channels: list[str] = Field(default_factory=list, max_length=30)
    apk_urls: list[str] = Field(default_factory=list, max_length=30)
    rotation_interval_hours: float = Field(default=4.0, ge=0.25, le=168.0)


@router.post("/analyze")
def analyze_betting_funnel_endpoint(body: BettingFunnelAnalyzeRequest):
    try:
        return analyze_betting_funnel(
            app_name=body.app_name,
            raw_funnel_text=body.raw_funnel_text,
            deposit_vpas=body.deposit_vpas,
            telegram_channels=body.telegram_channels,
            apk_urls=body.apk_urls,
            rotation_interval_hours=body.rotation_interval_hours,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc