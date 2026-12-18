"""API router for Advanced Email Forensics & Sender Identity Investigation (/api/email-forensics)."""

from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials

from app.security import Principal, bearer_scheme, get_current_principal
from app.services.custody_ledger import vault_ledger
from app.services.email_forensics_service import (
    MAX_EML_BYTES,
    EmlValidationError,
    analyze_eml_bytes,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

router = APIRouter(prefix="/api/email-forensics", tags=["Email Forensics"])

email_forensics_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("EMAIL_FORENSICS_RATE_LIMIT_MAX", "30")),
    window_seconds=int(os.getenv("EMAIL_FORENSICS_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(request: Request, principal: Principal | None) -> None:
    if principal is not None and principal.subject:
        key = f"email_forensics:user:{principal.subject}"
    else:
        host = request.client.host if request.client and request.client.host else "unknown"
        key = f"email_forensics:ip:{host}"
    allowed, _, retry_after = email_forensics_rate_limiter.check(key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded for email forensics. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


def _optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal | None:
    if credentials is None:
        return None
    return get_current_principal(credentials)


@router.post("/analyze-eml")
async def analyze_eml_upload(
    request: Request,
    file: UploadFile = File(...),
    preserve_in_vault: bool = Form(default=False),
    principal: Principal | None = Depends(_optional_principal),
) -> dict:
    """Analyze a raw .eml email file for header forensics, SPF/DKIM/DMARC, impersonation, and IOCs."""
    _enforce_rate_limit(request, principal)

    if preserve_in_vault and principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required to preserve evidence in the Digital Evidence Vault.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw_bytes = await file.read(MAX_EML_BYTES + 1)
    try:
        report = analyze_eml_bytes(file.filename or "", raw_bytes)
    except EmlValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    vault_receipt = None
    if preserve_in_vault and principal is not None:
        actor = principal.officer_id or principal.subject
        eml_artifact = vault_ledger.intake_artifact(
            filename=report["filename"],
            content=raw_bytes,
            actor=actor,
        )
        report_artifact = vault_ledger.intake_artifact(
            filename=f"{report['filename']}.forensic-report.json",
            content=json.dumps(report, indent=2).encode("utf-8"),
            actor=actor,
        )
        vault_receipt = {
            "preserved": True,
            "eml_artifact_id": eml_artifact["artifact_id"],
            "eml_sha256": report["sha256"],
            "report_artifact_id": report_artifact["artifact_id"],
        }

    return {
        **report,
        "vault_preservation": vault_receipt or {"preserved": False},
    }
