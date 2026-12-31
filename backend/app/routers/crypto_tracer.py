from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.crypto_p2p_tracer import (
    build_vda_freeze_notice,
    trace_crypto_p2p_flow,
)

router = APIRouter(prefix="/api/crypto", tags=["Crypto P2P Off-Ramp Tracer"])


class WalletHopInput(BaseModel):
    from_address: str = Field(..., min_length=6, max_length=120)
    to_address: str = Field(..., min_length=6, max_length=120)
    tx_hash: str = Field(default="", max_length=128)
    amount_usdt: float = Field(..., gt=0)
    dwell_minutes: float = Field(default=10.0, ge=0.0)
    exchange_tag: str = Field(default="", max_length=120)


class CryptoTraceRequest(BaseModel):
    indian_mule_account: str = Field(default="", max_length=64)
    indian_mule_ifsc: str = Field(default="", max_length=16)
    ncrp_ack_number: str = Field(default="3261230001945", max_length=40)
    asset: str = Field(default="USDT", max_length=16)
    hops: list[WalletHopInput] = Field(..., min_length=1, max_length=25)


class CryptoFreezeNoticeRequest(BaseModel):
    trace_result: dict
    investigating_officer: str = Field(default="PI S. Deshmukh", max_length=100)
    police_station: str = Field(default="Cyber Crime Police Station, Pune", max_length=140)
    officer_email: str = Field(default="cybercell.pune@mahapolice.gov.in", max_length=120)
    target_vasp_name: str = Field(default="Binance Law Enforcement Desk", max_length=120)
    target_vasp_email: str = Field(default="lawenforcement@binance.com", max_length=120)


@router.post("/trace")
def trace_crypto_endpoint(body: CryptoTraceRequest):
    try:
        return trace_crypto_p2p_flow(
            indian_mule_account=body.indian_mule_account,
            indian_mule_ifsc=body.indian_mule_ifsc,
            ncrp_ack_number=body.ncrp_ack_number,
            asset=body.asset,
            hops=[h.model_dump() for h in body.hops],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/freeze-notice")
def generate_crypto_freeze_notice_endpoint(body: CryptoFreezeNoticeRequest):
    return build_vda_freeze_notice(
        trace_result=body.trace_result,
        investigating_officer=body.investigating_officer,
        police_station=body.police_station,
        officer_email=body.officer_email,
        target_vasp_name=body.target_vasp_name,
        target_vasp_email=body.target_vasp_email,
    )