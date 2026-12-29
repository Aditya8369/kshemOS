"""API router for cross-channel entity resolution & syndicate deduplication."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.entity_resolution import resolve_entities

router = APIRouter(prefix="/api/entity-resolution", tags=["entity-resolution"])


class EntityResolveRequest(BaseModel):
    records: list[dict] = Field(default_factory=list)
    name_threshold: float = Field(default=0.88, ge=0.5, le=1.0)
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    signal_weights: dict[str, float] | None = None


@router.post("/resolve")
def resolve_entity_clusters(payload: EntityResolveRequest) -> dict:
    """Cluster scam reports into canonical syndicate entities with confidence-weighted provenance links."""
    return resolve_entities(
        payload.records,
        name_threshold=payload.name_threshold,
        min_confidence=payload.min_confidence,
        weights=payload.signal_weights,
    )
