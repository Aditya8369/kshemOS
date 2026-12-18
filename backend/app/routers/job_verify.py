"""API router for Job Scam Radar company, recruiter, offer-letter, and website verification."""

from __future__ import annotations

import os
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field

from app.services.job_verification_service import (
    MAX_OFFER_FILE_BYTES,
    OfferDocumentValidationError,
    evaluate_job_opportunity,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/job-verify", tags=["Job Scam Verification"])

job_verify_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("JOB_VERIFY_RATE_LIMIT_MAX", "30")),
    window_seconds=int(os.getenv("JOB_VERIFY_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(request: Request) -> None:
    client_host = request.client.host if request.client and request.client.host else "unknown"
    allowed, _, retry_after = job_verify_rate_limiter.check(f"job_verify:ip:{client_host}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for job verification. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class JobVerifyRequest(BaseModel):
    company_name: str = Field(default="", max_length=200)
    company_website: Optional[str] = Field(default=None, max_length=500)
    recruiter_name: Optional[str] = Field(default=None, max_length=150)
    recruiter_email: Optional[str] = Field(default=None, max_length=200)
    communication_channel: Optional[str] = Field(default=None, max_length=40)
    salary: str = Field(default="", max_length=120)
    message: str = Field(default="", max_length=4000)
    job_url: Optional[str] = Field(default=None, max_length=2048)


@router.post("/analyze")
def analyze_job_opportunity(payload: JobVerifyRequest, request: Request) -> dict:
    """Analyze company, recruiter, recruitment website, and job message signals."""
    _enforce_rate_limit(request)
    if not any(
        [
            payload.company_name.strip(),
            (payload.company_website or "").strip(),
            (payload.recruiter_email or "").strip(),
            payload.message.strip(),
            (payload.job_url or "").strip(),
        ]
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field (company, recruiter email, job URL, or message) to analyze.",
        )

    return evaluate_job_opportunity(
        company_name=payload.company_name,
        company_website=payload.company_website,
        recruiter_name=payload.recruiter_name,
        recruiter_email=payload.recruiter_email,
        communication_channel=payload.communication_channel,
        salary=payload.salary,
        message=payload.message,
        job_url=payload.job_url,
    )


@router.post("/analyze-offer")
async def analyze_job_opportunity_with_offer(
    request: Request,
    company_name: str = Form(default="", max_length=200),
    company_website: str = Form(default="", max_length=500),
    recruiter_name: str = Form(default="", max_length=150),
    recruiter_email: str = Form(default="", max_length=200),
    communication_channel: str = Form(default="", max_length=40),
    salary: str = Form(default="", max_length=120),
    message: str = Form(default="", max_length=4000),
    job_url: str = Form(default="", max_length=2048),
    offer_file: UploadFile | None = File(default=None),
) -> dict:
    """Analyze a recruitment opportunity including an uploaded offer-letter document (.pdf, .docx, .txt)."""
    _enforce_rate_limit(request)
    offer_filename: str | None = None
    offer_bytes: bytes | None = None

    if offer_file is not None and offer_file.filename:
        offer_filename = offer_file.filename
        offer_bytes = await offer_file.read(MAX_OFFER_FILE_BYTES + 1)

    try:
        return evaluate_job_opportunity(
            company_name=company_name,
            company_website=company_website or None,
            recruiter_name=recruiter_name or None,
            recruiter_email=recruiter_email or None,
            communication_channel=communication_channel or None,
            salary=salary,
            message=message,
            job_url=job_url or None,
            offer_filename=offer_filename,
            offer_bytes=offer_bytes,
        )
    except OfferDocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
