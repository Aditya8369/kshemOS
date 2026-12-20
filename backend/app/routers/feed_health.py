"""Read-only API router for threat intelligence feed freshness and source health."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services.feed_health import feed_health_service

router = APIRouter(prefix="/api/threat-feeds/health", tags=["Threat Feed Health"])


@router.get("")
def list_feed_health(health_state: str | None = None, feed_type: str | None = None):
    return {"sources": feed_health_service.list_health(health_state=health_state, feed_type=feed_type)}


@router.get("/{source_id}")
def get_feed_health(source_id: str):
    try:
        return feed_health_service.get_source_health(source_id=source_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
