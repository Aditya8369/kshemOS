"""API router for configurable evidence export redaction profiles and preflight review."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from app.security import Principal, get_current_principal
from pydantic import BaseModel, Field

from app.services.dpdp_sanitization import (
    RedactionVerificationError,
    sanitize_and_verify_export,
)
from app.services.export_redaction import export_redaction_service

router = APIRouter(prefix="/api/evidence/export-redaction", tags=["Evidence Export Redaction"])


class VerifiedExportRequest(BaseModel):
    payload: dict = Field(default_factory=dict)
    mask_types: list[str] | None = None


class PreflightRequest(BaseModel):
    profile_id: str = Field(..., min_length=2, max_length=64)
    file_format: str = Field(..., min_length=2, max_length=16)
    metadata: dict = Field(default_factory=dict)


class GenerateExportRequest(PreflightRequest):
    confirmed: bool = Field(default=False)


@router.post("/preflight")
def preflight_export(
    body: PreflightRequest,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return export_redaction_service.preflight_authorized(
            principal=principal, **body.model_dump()
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/generate")
def generate_export(
    body: GenerateExportRequest,
    principal: Principal = Depends(get_current_principal),
):
    try:
        return export_redaction_service.generate_redacted_export_authorized(
            principal=principal, **body.model_dump()
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/verify-and-export")
def verify_and_export_bundle(
    body: VerifiedExportRequest,
    principal: Principal = Depends(get_current_principal),
):
    """Sanitize a case bundle and run the fail-closed post-redaction PII verification gate."""
    try:
        result = sanitize_and_verify_export(
            body.payload,
            mask_types=body.mask_types,
        )
        return JSONResponse(status_code=200, content=result)
    except RedactionVerificationError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "code": "redaction_verification_failed",
                "policy_version": exc.policy_version,
                "leaked_counts": exc.leaked_counts,
                "detail": str(exc),
            },
        )
