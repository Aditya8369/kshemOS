from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.task_funnel_detector import analyze_task_scam_funnel

router = APIRouter(prefix="/api/task-scam", tags=["Fake Job & Task Scam Analyzer"])


class TaskScamAnalyzeRequest(BaseModel):
    message_text: str = Field(default="", max_length=5000)
    telegram_handle: str = Field(default="", max_length=80)
    claimed_brand: str = Field(default="", max_length=100)
    promised_daily_inr: float = Field(default=0.0, ge=0.0)
    already_paid_inr: float = Field(default=0.0, ge=0.0)
    next_deposit_asked_inr: float = Field(default=0.0, ge=0.0)


@router.post("/analyze")
def analyze_task_scam_endpoint(body: TaskScamAnalyzeRequest):
    try:
        return analyze_task_scam_funnel(
            message_text=body.message_text,
            telegram_handle=body.telegram_handle,
            claimed_brand=body.claimed_brand,
            promised_daily_inr=body.promised_daily_inr,
            already_paid_inr=body.already_paid_inr,
            next_deposit_asked_inr=body.next_deposit_asked_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc