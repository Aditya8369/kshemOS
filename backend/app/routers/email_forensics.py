from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.email_alignment_scorer import score_email_alignment
from app.services.header_parser import analyze_email_headers

router = APIRouter(prefix="/api/email-forensics", tags=["Email Header Forensics"])


class EmailHeaderRequest(BaseModel):
    raw_headers: str = Field(..., min_length=10, max_length=25000)


@router.post("/analyze")
def analyze_email_headers_endpoint(body: EmailHeaderRequest):
    try:
        return analyze_email_headers(body.raw_headers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/alignment")
def analyze_email_alignment_endpoint(body: EmailHeaderRequest):
    """Parse SPF/DKIM/DMARC verdicts and From/Return-Path alignment to score spoofing risk."""
    try:
        return score_email_alignment(body.raw_headers)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc