from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.packet_compiler import (
    compile_1930_complaint_packet,
    compile_i4c_packet_with_evidence,
    validate_ifsc,
    validate_utr,
)

router = APIRouter(prefix="/api/packet", tags=["1930 Complaint Packet Builder"])


class PacketTransferInput(BaseModel):
    timestamp_utc: str | None = Field(default=None, max_length=64)
    utr: str = Field(..., min_length=6, max_length=32)
    channel: str = Field(default="UPI", max_length=16)
    amount: float = Field(..., gt=0)
    remitter_bank: str = Field(default="SBI", max_length=80)
    beneficiary_account: str = Field(..., min_length=3, max_length=64)
    beneficiary_ifsc: str = Field(..., min_length=11, max_length=11)


class ComplaintPacketRequest(BaseModel):
    complainant_name: str = Field(..., min_length=2, max_length=120)
    mobile: str = Field(..., min_length=8, max_length=24)
    state: str = Field(default="Maharashtra", max_length=64)
    district: str = Field(default="Pune", max_length=64)
    scam_category: str = Field(
        default="Digital Arrest / Fake Authority Extortion", max_length=120
    )
    suspect_contact: str = Field(default="", max_length=120)
    narrative: str = Field(default="", max_length=2000)
    transfers: list[PacketTransferInput] = Field(..., min_length=1)


@router.get("/validate-identifiers")
def validate_banking_identifiers(
    utr: str = Query(..., min_length=1),
    ifsc: str = Query(..., min_length=1),
    channel: str = Query(default="UPI"),
):
    return {
        "utr": validate_utr(utr=utr, channel=channel),
        "ifsc": validate_ifsc(ifsc=ifsc),
    }


@router.post("/compile")
def compile_complaint_packet_endpoint(body: ComplaintPacketRequest):
    try:
        return compile_1930_complaint_packet(
            complainant_name=body.complainant_name,
            mobile=body.mobile,
            state=body.state,
            district=body.district,
            scam_category=body.scam_category,
            suspect_contact=body.suspect_contact,
            narrative=body.narrative,
            transfers=[t.model_dump() for t in body.transfers],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


packets_router = APIRouter(prefix="/api/packets", tags=["I4C Complaint Packet Compiler"])


@packets_router.post("/compile")
def compile_i4c_packet_endpoint(body: ComplaintPacketRequest):
    """Compile structured I4C / NCRB 1930 complaint packet returning JSON and printable HTML."""
    try:
        return compile_i4c_packet_with_evidence(
            complainant_name=body.complainant_name,
            mobile=body.mobile,
            state=body.state,
            district=body.district,
            scam_category=body.scam_category,
            suspect_contact=body.suspect_contact,
            narrative=body.narrative,
            transfers=[t.model_dump() for t in body.transfers],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc