"""
FastAPI Router for TRAI TCCCPR SMS Header & DLT Template Spoofing Verifier.
Prefix: /api/sms-verifier
"""

from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException

from app.models import (
    SmsHeaderVerifyRequest,
    SmsHeaderVerifyResponse,
    UrlUnshortenRequest,
    UrlUnshortenResponse,
)
from app.services import sms_header_verifier
from app.services.dlt_cache_verifier import dlt_sender_cache
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/sms-verifier", tags=["TRAI SMS Header & DLT Verifier"])


class CachedSenderVerifyRequest(BaseModel):
    sender_id: str = Field(..., min_length=2, max_length=32)


@router.post("/verify", response_model=SmsHeaderVerifyResponse)
def verify_sms_header_and_dlt_endpoint(payload: SmsHeaderVerifyRequest):
    """
    Verify incoming SMS sender header and message content:
    - Parses TRAI 6-character header format (Access Provider + Circle Code + Entity ID).
    - Detects illegal commercial SMS from personal 10-digit SIMs (Regulation 14 violation).
    - Checks registered Principal Entities (DLT blockchain whitelist).
    - Matches approved DLT Content Templates, detecting scrubbing bypass and urgency tampering.
    - Recursively unshortens phishing URLs (bit.ly, tinyurl, is.gd) revealing destination domain and host IP.
    """
    try:
        return sms_header_verifier.verify_sms_and_header(payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"SMS verification error: {exc}")


@router.post("/unshorten", response_model=UrlUnshortenResponse)
def unshorten_url_endpoint(payload: UrlUnshortenRequest):
    """
    Recursively traces HTTP redirects for shortened URLs up to 5 hops,
    extracting intermediate hop status codes, final destination domain, and DNS IP.
    """
    try:
        return sms_header_verifier.unshorten_url_service(payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"URL unshortening error: {exc}")


@router.get("/dlt-directory")
def get_dlt_directory_endpoint() -> Dict[str, Any]:
    """
    Retrieve reference directory of TRAI Access Providers, Telecom Circles, and
    DLT-registered Principal Entities (SBI, HDFC, ICICI, UIDAI, Income Tax, etc.).
    """
    return sms_header_verifier.get_dlt_registered_directory()


@router.post("/verify-cached")
def verify_sender_cached_endpoint(payload: CachedSenderVerifyRequest) -> Dict[str, Any]:
    """Verify a DLT sender ID using the bounded TTL cache and lookalike spoof detector."""
    try:
        return dlt_sender_cache.verify(payload.sender_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/cache/stats")
def get_dlt_cache_stats() -> Dict[str, Any]:
    """Return hit/miss telemetry for the DLT sender-ID TTL cache."""
    return dlt_sender_cache.stats()


sms_fusion_router = APIRouter(prefix="/api/sms", tags=["Unified SMS + Link Risk Fusion"])


@sms_fusion_router.post("/verify-full")
def verify_sms_full_endpoint(payload: SmsHeaderVerifyRequest) -> Dict[str, Any]:
    """
    Unified SMS Header + Link Redirect Chain Risk Fusion endpoint returning
    DLT PE/template match status, resolved redirect chain hops, final IP/domain
    reputation, and combined verdict.
    """
    return sms_header_verifier.verify_sms_full_fusion(
        sender_header=payload.sender_header,
        message_body=payload.message_body,
        claimed_brand=payload.claimed_brand,
    )
