from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.data.simulator_scenarios import SIMULATOR_SCENARIOS
from app.services.simulator_replay import replay_scenario_turns

router = APIRouter(prefix="/api/simulator", tags=["Digital Arrest Call Simulator"])


class ReplayScenarioRequest(BaseModel):
    intervention_threshold: int = Field(default=60, ge=1, le=100)
    custom_turns: list[str] | None = None


class StepEvaluationRequest(BaseModel):
    scenario_id: str = Field(..., min_length=1)
    node_id: str = Field(..., min_length=1)
    choice_id: str = Field(..., min_length=1)
    current_risk_score: int = Field(default=30, ge=0, le=100)


@router.get("/scenarios")
def list_simulator_scenarios():
    return {
        "scenarios": [
            {
                "scenario_id": s["scenario_id"],
                "title": s["title"],
                "difficulty": s["difficulty"],
                "caller_persona": s["caller_persona"],
                "caller_number": s["caller_number"],
                "briefing": s["briefing"],
                "start_node_id": s["start_node_id"],
            }
            for s in SIMULATOR_SCENARIOS.values()
        ]
    }


@router.get("/scenarios/{scenario_id}")
def get_simulator_scenario(scenario_id: str):
    scenario = SIMULATOR_SCENARIOS.get(scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return scenario


@router.post("/evaluate")
def evaluate_simulator_step(body: StepEvaluationRequest):
    scenario = SIMULATOR_SCENARIOS.get(body.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    node = scenario["nodes"].get(body.node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Scenario node not found")

    choice = next(
        (c for c in node.get("choices", []) if c["choice_id"] == body.choice_id),
        None,
    )
    if not choice:
        raise HTTPException(status_code=400, detail="Invalid choice for current node")

    updated_risk = max(0, min(100, body.current_risk_score + choice["risk_delta"]))
    next_node = scenario["nodes"].get(choice["next_node_id"])

    return {
        "scenario_id": body.scenario_id,
        "evaluated_node_id": body.node_id,
        "choice_id": choice["choice_id"],
        "updated_risk_score": updated_risk,
        "pii_exposed": choice["pii_exposed"],
        "missed_red_flags": choice["missed_red_flags"],
        "node_red_flags": node.get("red_flags", []),
        "feedback": choice["feedback"],
        "recommended_response": choice["recommended_response"],
        "next_node": next_node,
    }


@router.get("/scenarios/{scenario_id}/replay")
def get_scenario_replay(
    scenario_id: str,
    intervention_threshold: int = Query(default=60, ge=1, le=100),
):
    """Deterministically replay a simulator scenario with turn-by-turn risk attribution."""
    try:
        return replay_scenario_turns(
            scenario_id,
            intervention_threshold=intervention_threshold,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/scenarios/{scenario_id}/replay")
def post_scenario_replay(scenario_id: str, body: ReplayScenarioRequest):
    """Replay a built-in scenario or custom dialogue turns with risk attribution timeline."""
    try:
        return replay_scenario_turns(
            scenario_id,
            intervention_threshold=body.intervention_threshold,
            custom_turns=body.custom_turns,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc