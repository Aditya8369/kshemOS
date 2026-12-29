"""API router for Scam Victim Risk Propagation Simulator (/api/risk-propagation)."""

from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.risk_propagation_service import (
    add_what_if_scenario,
    create_simulation,
    delete_simulation,
    get_simulation,
    list_simulations,
    run_simulation,
)

router = APIRouter(prefix="/api/risk-propagation", tags=["Risk Propagation Simulator"])

rp_rate_limiter = SlidingWindowRateLimiter(
    max_requests=int(os.getenv("RISK_PROPAGATION_RATE_LIMIT_MAX", "40")),
    window_seconds=int(os.getenv("RISK_PROPAGATION_RATE_LIMIT_WINDOW", "60")),
)


def _enforce_rate_limit(principal: Principal) -> None:
    allowed, _, retry_after = rp_rate_limiter.check(f"rprop:user:{principal.subject}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )


class SimulationCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    source_entity_id: str = Field(..., min_length=1, max_length=120)
    incident_reference: Optional[str] = Field(default=None, max_length=120)
    max_depth: int = Field(default=3, ge=1, le=6)
    entities: list[dict[str, Any]] = Field(..., min_length=1)
    relationships: list[dict[str, Any]] = Field(default_factory=list)


class SimulationRunRequest(BaseModel):
    max_depth: Optional[int] = Field(default=None, ge=1, le=6)


class ScenarioCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    hypothetical_relationships: list[dict[str, Any]] = Field(default_factory=list)
    max_depth: Optional[int] = Field(default=None, ge=1, le=6)


@router.post("/simulations", status_code=status.HTTP_201_CREATED)
def post_simulation(
    payload: SimulationCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    try:
        return create_simulation(
            principal.subject,
            title=payload.title.strip(),
            source_entity_id=payload.source_entity_id.strip(),
            entities=payload.entities,
            relationships=payload.relationships,
            max_depth=payload.max_depth,
            incident_reference=payload.incident_reference,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/simulations")
def get_simulations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    all_items = list_simulations(principal.subject)
    return {"items": all_items[offset : offset + limit], "total": len(all_items), "limit": limit, "offset": offset}


@router.get("/simulations/{simulation_id}")
def get_simulation_detail(simulation_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    sim = get_simulation(simulation_id, principal.subject)
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return sim


@router.post("/simulations/{simulation_id}/run")
def post_run_simulation(
    simulation_id: str,
    payload: SimulationRunRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    sim = run_simulation(simulation_id, principal.subject, max_depth=payload.max_depth)
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return sim


@router.post("/simulations/{simulation_id}/scenarios", status_code=status.HTTP_201_CREATED)
def post_scenario(
    simulation_id: str,
    payload: ScenarioCreateRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    _enforce_rate_limit(principal)
    scn = add_what_if_scenario(
        simulation_id,
        principal.subject,
        name=payload.name.strip(),
        hypothetical_relationships=payload.hypothetical_relationships,
        max_depth=payload.max_depth,
    )
    if not scn:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return scn


@router.get("/simulations/{simulation_id}/graph")
def get_simulation_graph(simulation_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    sim = get_simulation(simulation_id, principal.subject)
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return {"nodes": sim["result"]["nodes"], "edges": sim["result"]["edges"], "exposure_paths": sim["result"]["exposure_paths"]}


@router.get("/simulations/{simulation_id}/recommendations")
def get_simulation_recommendations(simulation_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    sim = get_simulation(simulation_id, principal.subject)
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return {"recommendations": sim["result"]["recommendations"]}


@router.get("/simulations/{simulation_id}/report")
def get_simulation_report(simulation_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    sim = get_simulation(simulation_id, principal.subject)
    if not sim:
        raise HTTPException(status_code=404, detail="Simulation not found")
    return {
        "report_type": "scam_victim_risk_propagation_report",
        "simulation_id": sim["simulation_id"],
        "title": sim["title"],
        "incident_reference": sim["incident_reference"],
        "summary": sim["result"]["summary"],
        "exposure_paths": sim["result"]["exposure_paths"],
        "scenarios": sim["scenarios"],
        "recommendations": sim["result"]["recommendations"],
        "disclaimer": sim["result"]["disclaimer"],
    }


@router.delete("/simulations/{simulation_id}")
def remove_simulation(simulation_id: str, principal: Principal = Depends(get_current_principal)) -> dict:
    _enforce_rate_limit(principal)
    if not delete_simulation(simulation_id, principal.subject):
        raise HTTPException(status_code=404, detail="Simulation not found")
    return {"deleted": True, "simulation_id": simulation_id}
