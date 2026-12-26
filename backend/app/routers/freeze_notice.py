from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.nodal_notice_builder import (
    NODAL_BANK_DIRECTORY,
    build_nodal_freeze_notice,
    resolve_bank_nodal_info,
)

router = APIRouter(prefix="/api/freeze-notice", tags=["Bank Nodal Freeze Notice"])


class FreezeTransferHop(BaseModel):
    utr: str = Field(..., min_length=6, max_length=32)
    channel: str = Field(default="UPI", max_length=16)
    beneficiary_account: str = Field(..., min_length=3, max_length=64)
    beneficiary_ifsc: str = Field(..., min_length=4, max_length=11)
    amount: float = Field(..., gt=0)


class NodalNoticeRequest(BaseModel):
    ncrp_ack_number: str = Field(default="3261226001945", max_length=40)
    police_station: str = Field(default="Cyber Crime Police Station, Pune", max_length=120)
    district: str = Field(default="Pune", max_length=64)
    state: str = Field(default="Maharashtra", max_length=64)
    investigating_officer: str = Field(default="PI S. Deshmukh", max_length=100)
    officer_contact: str = Field(default="cybercell.pune@mahapolice.gov.in", max_length=120)
    scam_category: str = Field(default="Digital Arrest / Fake Authority Extortion", max_length=120)
    transfers: list[FreezeTransferHop] = Field(..., min_length=1, max_length=25)


@router.get("/directory")
def get_nodal_directory():
    return {
        "count": len(NODAL_BANK_DIRECTORY),
        "banks": [
            {"prefix": prefix, **meta} for prefix, meta in NODAL_BANK_DIRECTORY.items()
        ],
    }


@router.get("/resolve-ifsc")
def resolve_ifsc_endpoint(ifsc: str = Query(..., min_length=4, max_length=11)):
    return resolve_bank_nodal_info(ifsc)


@router.post("/generate")
def generate_nodal_notice_endpoint(body: NodalNoticeRequest):
    try:
        return build_nodal_freeze_notice(
            ncrp_ack_number=body.ncrp_ack_number,
            police_station=body.police_station,
            district=body.district,
            state=body.state,
            investigating_officer=body.investigating_officer,
            officer_contact=body.officer_contact,
            scam_category=body.scam_category,
            transfers=[t.model_dump() for t in body.transfers],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc