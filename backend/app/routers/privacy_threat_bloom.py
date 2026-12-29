"""API router for privacy-preserving Bloom filter and k-anonymity threat sharing."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.bloom_delta_sync import delta_regional_bloom
from app.services.privacy_threat_bloom import k_anon_index, regional_bloom

router = APIRouter(prefix="/api/privacy-bloom", tags=["privacy-bloom"])


class IndicatorRequest(BaseModel):
    indicator: str = Field(..., min_length=1)


@router.post("/insert")
def insert_threat_indicator(payload: IndicatorRequest) -> dict:
    """Insert a suspect indicator into the Bloom filter and k-anonymity bucket index."""
    regional_bloom.add(payload.indicator)
    epoch = delta_regional_bloom.add(payload.indicator)
    prefix = k_anon_index.add_indicator(payload.indicator)
    return {"inserted": True, "k_anon_prefix": prefix, "epoch": epoch}


@router.post("/check")
def check_threat_indicator(payload: IndicatorRequest) -> dict:
    """Check probable membership in the regional Bloom filter."""
    return {"might_exist": regional_bloom.might_contain(payload.indicator)}


@router.get("/k-anonymity/{prefix}")
def query_k_anonymity_bucket(prefix: str) -> dict:
    """Return matching SHA-256 suffixes for a 5-character hash prefix."""
    p = prefix.strip().lower()[:5]
    return {"prefix": p, "suffixes": k_anon_index.query_prefix(p)}


@router.get("/telemetry")
def get_bloom_telemetry() -> dict:
    """Return Bloom filter saturation and estimated false-positive telemetry."""
    return delta_regional_bloom.get_telemetry()


@router.get("/delta-sync")
def sync_bloom_delta(since_epoch: int = Query(default=0, ge=0)) -> dict:
    """Return compact incremental delta payload since the requested epoch, or full sync if stale."""
    try:
        return delta_regional_bloom.export_delta(since_epoch=since_epoch)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
