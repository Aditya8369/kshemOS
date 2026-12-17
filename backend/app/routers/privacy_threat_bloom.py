"""API router for privacy-preserving Bloom filter and k-anonymity threat sharing."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.privacy_threat_bloom import k_anon_index, regional_bloom

router = APIRouter(prefix="/api/privacy-bloom", tags=["privacy-bloom"])


class IndicatorRequest(BaseModel):
    indicator: str = Field(..., min_length=1)


@router.post("/insert")
def insert_threat_indicator(payload: IndicatorRequest) -> dict:
    """Insert a suspect indicator into the Bloom filter and k-anonymity bucket index."""
    regional_bloom.add(payload.indicator)
    prefix = k_anon_index.add_indicator(payload.indicator)
    return {"inserted": True, "k_anon_prefix": prefix}


@router.post("/check")
def check_threat_indicator(payload: IndicatorRequest) -> dict:
    """Check probable membership in the regional Bloom filter."""
    return {"might_exist": regional_bloom.might_contain(payload.indicator)}


@router.get("/k-anonymity/{prefix}")
def query_k_anonymity_bucket(prefix: str) -> dict:
    """Return matching SHA-256 suffixes for a 5-character hash prefix."""
    p = prefix.strip().lower()[:5]
    return {"prefix": p, "suffixes": k_anon_index.query_prefix(p)}
