"""API router for configurable evidence export redaction profiles and preflight review."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from app.security import Principal, get_current_principal
from pydantic import BaseModel, Field

from app.services.export_redaction import export_redaction_service

router = APIRouter(prefix="/api/evidence/export-redaction", tags=["Evidence Export Redaction"])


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
