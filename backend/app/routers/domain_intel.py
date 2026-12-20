"""API router for cross-platform phishing domain & typo-squatting detection."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.typosquat_engine import PROTECTED_DOMAINS, analyze_domain

router = APIRouter(prefix="/api/domain-intel", tags=["domain-intel"])


class DomainScanRequest(BaseModel):
    url_or_domain: str = Field(..., min_length=1, description="URL or domain to inspect")


@router.post("/scan")
def scan_domain(payload: DomainScanRequest) -> dict:
    """Scan a URL or domain for lookalike, homoglyph, and typo-squatting indicators."""
    result = analyze_domain(payload.url_or_domain)
    return {
        "input_value": result.input_value,
        "normalized_host": result.normalized_host,
        "risk_score": result.risk_score,
        "verdict": result.verdict,
        "matched_domain": result.matched_domain,
        "similarity": result.similarity,
        "techniques": result.techniques,
        "recommendations": result.recommendations,
    }


@router.get("/registry")
def get_protected_registry() -> dict:
    """Return the curated list of protected banking, UPI, and government domains."""
    return {"protected_domains": list(PROTECTED_DOMAINS)}
