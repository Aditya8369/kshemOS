from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.reputation_registry import (
    list_top_flagged,
    lookup_reputation,
    submit_reputation_report,
)

router = APIRouter(prefix="/api/reputation", tags=["Reputation Registry"])


class ReputationReportRequest(BaseModel):
    identifier: str | None = Field(default=None, max_length=160)
    identifier_hash: str | None = Field(default=None, max_length=64)
    identifier_type: str | None = Field(default=None, max_length=24)
    category: str = Field(default="digital_arrest", max_length=40)


@router.get("/lookup")
def lookup_identifier_reputation(
    identifier: str | None = Query(default=None),
    identifier_hash: str | None = Query(default=None),
):
    try:
        return lookup_reputation(
            raw_identifier=identifier,
            identifier_hash=identifier_hash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/report")
def report_scam_identifier(body: ReputationReportRequest):
    try:
        return submit_reputation_report(
            category=body.category,
            raw_identifier=body.identifier,
            identifier_hash=body.identifier_hash,
            identifier_type=body.identifier_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/trending")
def get_trending_scam_identifiers(limit: int = Query(default=8, ge=1, le=25)):
    return {"items": list_top_flagged(limit=limit)}