from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.data.vernacular_templates import (
    SUPPORTED_LANGUAGES,
    resolve_vernacular_advisory,
    validate_all_templates,
)

router = APIRouter(prefix="/api/vernacular", tags=["Vernacular Scam Alerts"])


class AdvisoryPreviewRequest(BaseModel):
    scenario: str = Field(default="digital_arrest", min_length=1)
    lang: str = Field(default="en", min_length=1)
    variables: dict[str, str | int | float] = Field(default_factory=dict)


@router.get("/languages")
def list_supported_languages():
    return {
        "languages": [
            {"code": code, **meta} for code, meta in SUPPORTED_LANGUAGES.items()
        ]
    }


@router.get("/validate")
def validate_vernacular_templates():
    """Validate all vernacular alert templates for schema compliance and placeholder parity."""
    return validate_all_templates()


@router.get("/advisory")
def get_vernacular_advisory(
    scenario: str = Query(default="digital_arrest"),
    lang: str = Query(default="hi"),
):
    try:
        return resolve_vernacular_advisory(scenario=scenario, lang=lang)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/preview")
def preview_vernacular_advisory(payload: AdvisoryPreviewRequest):
    """Render an advisory with deterministic English fallback and HTML-escaped interpolation."""
    try:
        return resolve_vernacular_advisory(
            scenario=payload.scenario,
            lang=payload.lang,
            variables=payload.variables,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc