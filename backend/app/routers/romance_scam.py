from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.romance_scam_checker import (
    SAFETY_CHECKLIST,
    evaluate_romance_scam,
)

router = APIRouter(prefix="/api/romance-scam", tags=["Matrimonial & Romance Scam Checker"])


class RomanceScamEvaluateRequest(BaseModel):
    platform_name: str = Field(default="Matrimonial Portal", max_length=100)
    claimed_profession: str = Field(default="", max_length=120)
    claimed_location: str = Field(default="", max_length=120)
    contact_handle: str = Field(default="", max_length=120)
    chat_transcript: str = Field(default="", max_length=8000)
    profile_photo_reverse_hits: int = Field(default=0, ge=0, le=50)
    refuses_video_call: bool = Field(default=False)
    demanded_amount_inr: float = Field(default=0.0, ge=0.0)


@router.get("/checklist")
def get_romance_safety_checklist():
    return {"checklist": SAFETY_CHECKLIST}


@router.post("/evaluate")
def evaluate_romance_scam_endpoint(body: RomanceScamEvaluateRequest):
    try:
        return evaluate_romance_scam(
            platform_name=body.platform_name,
            claimed_profession=body.claimed_profession,
            claimed_location=body.claimed_location,
            contact_handle=body.contact_handle,
            chat_transcript=body.chat_transcript,
            profile_photo_reverse_hits=body.profile_photo_reverse_hits,
            refuses_video_call=body.refuses_video_call,
            demanded_amount_inr=body.demanded_amount_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc