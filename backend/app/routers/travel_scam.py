from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.travel_scam_verifier import (
    OFFICIAL_PILGRIMAGE_DIRECTORY,
    SAFETY_CHECKLIST,
    verify_travel_booking_portal,
)

router = APIRouter(prefix="/api/travel-scam", tags=["Pilgrimage & Travel Scam Verifier"])


class TravelScamVerifyRequest(BaseModel):
    portal_url: str = Field(default="", max_length=500)
    service_type: str = Field(default="chardham_helicopter", max_length=64)
    upi_vpa: str = Field(default="", max_length=120)
    contact_number: str = Field(default="", max_length=64)
    page_or_chat_text: str = Field(default="", max_length=5000)
    demanded_advance_inr: float = Field(default=0.0, ge=0.0)


@router.get("/directory")
def get_official_travel_directory():
    return {
        "directory": OFFICIAL_PILGRIMAGE_DIRECTORY,
        "checklist": SAFETY_CHECKLIST,
    }


@router.post("/verify")
def verify_travel_scam_endpoint(body: TravelScamVerifyRequest):
    try:
        return verify_travel_booking_portal(
            portal_url=body.portal_url,
            service_type=body.service_type,
            upi_vpa=body.upi_vpa,
            contact_number=body.contact_number,
            page_or_chat_text=body.page_or_chat_text,
            demanded_advance_inr=body.demanded_advance_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc