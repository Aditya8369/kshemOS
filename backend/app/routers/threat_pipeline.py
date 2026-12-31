"""API router for correlated multi-modal threat fusion, OCC graph ingestion, and safeguard gating."""

from __future__ import annotations

from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services import threat_pipeline
from app.services.security_event_correlation import SecurityEventCreate, ingest_event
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
    notes: str = Field(default="")


@router.post("/correlate")
def correlate_threat_endpoint(
    payload: CorrelateThreatRequest,
    principal: Principal = Depends(require_principal_roles(
        "officer", "supervisor", "commander", "command_officer", "admin"
    )),
) -> dict:
    """Correlate multi-modal signals and register normalized security events."""
    result = threat_pipeline.correlate_threat(payload.model_dump())

    iocs = result.get("iocs") or {}
    indicators = {
        "domain": list(iocs.get("domains") or [])[:50],
        "sender": (
            list(iocs.get("phones") or [])[:25]
            + list(iocs.get("vpas") or [])[:25]
        )[:50],
    }
    indicators = {key: values for key, values in indicators.items() if values}

    if indicators:
        event = SecurityEventCreate(
            source="threat_pipeline",
            event_type="threat_correlation",
            occurred_at=int(datetime.now(timezone.utc).timestamp() * 1000),
            incident_id=result["incident_id"],
            indicators=indicators,
            metadata={
                "jurisdiction": result.get("jurisdiction"),
                "risk_band": (result.get("fusion") or {}).get("risk_band"),
                "fused_probability": (result.get("fusion") or {}).get(
                    "fused_probability"
                ),
                "signal_types": sorted((result.get("signals") or {}).keys()),
            },
        )
        result["security_correlation"] = ingest_event(event)
    else:
        result["security_correlation"] = {
            "event_id": None,
            "duplicate": False,
            "campaigns": [],
        }

    return result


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
    principal: Principal = Depends(require_principal_roles(
        "supervisor", "commander", "command_officer", "admin"
    )),
) -> dict:
    """Explicit human signoff required before submitting a staged 1930 outbox dispatch.

    Approver identity comes from the verified principal, never the request body.
    """
    try:
        return threat_pipeline.approve_safeguard_proposal(
            proposal_id,
            officer_id=principal.officer_id or principal.subject,
            notes=payload.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
