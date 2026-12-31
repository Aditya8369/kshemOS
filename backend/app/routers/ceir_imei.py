from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.ceir_imei_helper import (
    CEIR_PORTALS,
    CEIR_SUBMISSION_CHECKLIST,
    prepare_ceir_block_request,
)

router = APIRouter(prefix="/api/ceir", tags=["Sanchar Saathi / CEIR IMEI Block Helper"])


class CeirPrepareBlockRequest(BaseModel):
    owner_name: str = Field(default="", max_length=120)
    mobile_number_1: str = Field(default="", max_length=20)
    mobile_number_2: str = Field(default="", max_length=20)
    imei_1: str = Field(..., min_length=1, max_length=24)
    imei_2: str = Field(default="", max_length=24)
    device_brand: str = Field(default="", max_length=64)
    device_model: str = Field(default="", max_length=80)
    lost_date: str = Field(default="", max_length=32)
    lost_place: str = Field(default="", max_length=160)
    state: str = Field(default="Maharashtra", max_length=64)
    district: str = Field(default="", max_length=80)
    police_station: str = Field(default="", max_length=120)
    police_complaint_no: str = Field(default="", max_length=64)
    police_complaint_date: str = Field(default="", max_length=32)
    has_invoice: bool = Field(default=True)
    has_duplicate_sim_otp: bool = Field(default=False)
    contact_email: str = Field(default="", max_length=140)


@router.get("/checklist")
def get_ceir_checklist():
    return {
        "portals": CEIR_PORTALS,
        "checklist": CEIR_SUBMISSION_CHECKLIST,
    }


@router.post("/prepare-block")
def prepare_ceir_block_endpoint(body: CeirPrepareBlockRequest):
    try:
        return prepare_ceir_block_request(
            owner_name=body.owner_name,
            mobile_number_1=body.mobile_number_1,
            mobile_number_2=body.mobile_number_2,
            imei_1=body.imei_1,
            imei_2=body.imei_2,
            device_brand=body.device_brand,
            device_model=body.device_model,
            lost_date=body.lost_date,
            lost_place=body.lost_place,
            state=body.state,
            district=body.district,
            police_station=body.police_station,
            police_complaint_no=body.police_complaint_no,
            police_complaint_date=body.police_complaint_date,
            has_invoice=body.has_invoice,
            has_duplicate_sim_otp=body.has_duplicate_sim_otp,
            contact_email=body.contact_email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc