from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.freeze_impact import simulate_freeze_intervention

router = APIRouter(prefix="/api/graph-sim", tags=["What-If Freeze Graph Simulator"])


class FreezeSimulationRequest(BaseModel):
    frozen_accounts: list[str] = Field(default_factory=list, max_length=20)


@router.get("/baseline")
def get_baseline_network():
    return simulate_freeze_intervention(frozen_accounts=[])


@router.post("/simulate")
def run_freeze_simulation(body: FreezeSimulationRequest):
    return simulate_freeze_intervention(frozen_accounts=body.frozen_accounts)