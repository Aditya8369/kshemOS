from fastapi import APIRouter, HTTPException, Query

from app.data.vernacular_templates import (
    SUPPORTED_LANGUAGES,
    VERNACULAR_ADVISORIES,
)

router = APIRouter(prefix="/api/vernacular", tags=["Vernacular Scam Alerts"])


@router.get("/languages")
def list_supported_languages():
    return {
        "languages": [
            {"code": code, **meta} for code, meta in SUPPORTED_LANGUAGES.items()
        ]
    }


@router.get("/advisory")
def get_vernacular_advisory(
    scenario: str = Query(default="digital_arrest"),
    lang: str = Query(default="hi"),
):
    sc_key = (scenario or "digital_arrest").strip().lower()
    lang_key = (lang or "hi").strip().lower()

    advisory_group = VERNACULAR_ADVISORIES.get(sc_key)
    if not advisory_group:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown advisory scenario '{sc_key}'. Available: {', '.join(VERNACULAR_ADVISORIES.keys())}",
        )

    lang_meta = SUPPORTED_LANGUAGES.get(lang_key)
    if not lang_meta:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported language '{lang_key}'. Supported: {', '.join(SUPPORTED_LANGUAGES.keys())}",
        )

    localized = advisory_group["templates"][lang_key]
    return {
        "scenario_key": sc_key,
        "risk_level": advisory_group["risk_level"],
        "language": {
            "code": lang_key,
            **lang_meta,
        },
        "advisory": localized,
    }