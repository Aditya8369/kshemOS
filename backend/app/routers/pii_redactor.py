from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.scrubber_engine import (
    DEFAULT_CATEGORIES,
    redact_pii_text,
    restore_pii_text,
)

router = APIRouter(prefix="/api/pii", tags=["PII Redactor & Safe Sharing"])


class RedactRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=50000)
    enabled_categories: list[str] | None = Field(default=None)


class RestoreRequest(BaseModel):
    redacted_text: str = Field(..., min_length=1, max_length=50000)
    token_map: dict[str, str] = Field(default_factory=dict)


@router.get("/categories")
def list_redaction_categories():
    return {"categories": DEFAULT_CATEGORIES}


@router.post("/redact")
def redact_pii_endpoint(body: RedactRequest):
    try:
        return redact_pii_text(
            raw_text=body.text,
            enabled_categories=body.enabled_categories,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/restore")
def restore_pii_endpoint(body: RestoreRequest):
    try:
        return restore_pii_text(
            redacted_text=body.redacted_text,
            token_map=body.token_map,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc