"""API router for correlated multi-modal threat fusion, OCC graph ingestion, and safeguard gating."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import threat_pipeline
from app.services.entity_resolution import entity_registry

router = APIRouter(prefix="/api/pipeline", tags=["Correlated Threat Pipeline"])


class CorrelateThreatRequest(BaseModel):
    incident_id: Optional[str] = None
    jurisdiction: str = Field(default="Central Zone")
    transcript: str = Field(default="")
    suspect_name: str = Field(default="")
    suspect_phone: Optional[str] = None
    suspect_vpa: Optional[str] = None
    beneficiary_account: Optional[str] = None
    beneficiary_ifsc: Optional[str] = None
    utr_number: Optional[str] = None
    urls: list[str] = Field(default_factory=list)
    transfers: list[dict] = Field(default_factory=list)
    audio_deepfake_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    domain_intel_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    telecom_cli_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    upi_risk_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class ProposalApproveRequest(BaseModel):
    officer_id: str = Field(..., min_length=1)
    notes: str = Field(default="")


@router.post("/correlate")
def correlate_threat_endpoint(payload: CorrelateThreatRequest) -> dict:
    """Correlate multi-modal signals, resolve entities, ingest OCC graph edges, and stage safeguards."""
    return threat_pipeline.correlate_threat(payload.model_dump())


@router.get("/clusters/{cluster_id}")
def get_entity_cluster(cluster_id: str) -> dict:
    """Fetch an incrementally maintained canonical entity cluster."""
    cluster = entity_registry.get_cluster(cluster_id)
    if cluster is None:
        raise HTTPException(status_code=404, detail="Entity cluster not found")
    return cluster


@router.get("/proposals")
def list_safeguard_proposals(status: Optional[str] = None) -> dict:
    """List human-gated safeguard staging proposals."""
    return {"items": threat_pipeline.list_proposals(status_filter=status)}


@router.post("/proposals/{proposal_id}/approve")
def approve_safeguard_proposal_endpoint(
    proposal_id: str,
    payload: ProposalApproveRequest,
) -> dict:
    """Explicit human signoff required before submitting a staged 1930 outbox dispatch."""
    try:
        return threat_pipeline.approve_safeguard_proposal(
            proposal_id,
            officer_id=payload.officer_id,
            notes=payload.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
