"""API router for analyst workload board and queue ageing metrics."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.workload_board import workload_board_service

router = APIRouter(prefix="/api/incidents/workload-board", tags=["Analyst Workload Board"])


class WorkloadBoardRequest(BaseModel):
    incidents: list[dict] = Field(default_factory=list)
    severity: str | None = None
    team_id: str | None = None


@router.post("")
def get_workload_board(body: WorkloadBoardRequest, x_actor_role: str = Header(default="supervisor")):
    if x_actor_role not in {"supervisor", "commander", "admin"}:
        raise HTTPException(status_code=403, detail="Supervisor role required")
    return workload_board_service.compute_board(
        incidents=body.incidents,
        severity_filter=body.severity,
        team_filter=body.team_id,
    )
