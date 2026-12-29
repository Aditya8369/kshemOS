from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.data.drill_scenarios import DRILL_SCENARIOS

router = APIRouter(prefix="/api/training-drills", tags=["Scam Defense Training Drills"])


class DrillEvaluateRequest(BaseModel):
    scenario_id: str = Field(..., min_length=2, max_length=64)
    step_id: str = Field(..., min_length=1, max_length=64)
    option_id: str = Field(..., min_length=1, max_length=16)
    timed_out: bool = Field(default=False)


@router.get("/scenarios")
def list_drill_scenarios():
    return {
        "count": len(DRILL_SCENARIOS),
        "scenarios": DRILL_SCENARIOS,
    }


@router.get("/scenarios/{scenario_id}")
def get_drill_scenario(scenario_id: str):
    match = next((s for s in DRILL_SCENARIOS if s["scenario_id"] == scenario_id), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"Scenario '{scenario_id}' not found.")
    return match


@router.post("/evaluate")
def evaluate_drill_choice(body: DrillEvaluateRequest):
    scenario = next((s for s in DRILL_SCENARIOS if s["scenario_id"] == body.scenario_id), None)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found.")

    step = next((st for st in scenario["steps"] if st["step_id"] == body.step_id), None)
    if not step:
        raise HTTPException(status_code=404, detail="Drill step not found.")

    if body.timed_out:
        return {
            "scenario_id": body.scenario_id,
            "step_id": body.step_id,
            "timed_out": True,
            "is_safe": False,
            "score_delta": 0,
            "feedback": (
                "Panic timer expired! Scammers rely on artificial countdowns to force rushed mistakes. "
                "When rushed, always hang up and verify independently."
            ),
            "next_step_id": None,
        }

    option = next((op for op in step["options"] if op["option_id"] == body.option_id), None)
    if not option:
        raise HTTPException(status_code=404, detail="Option not found.")

    return {
        "scenario_id": body.scenario_id,
        "step_id": body.step_id,
        "option_id": body.option_id,
        "timed_out": False,
        "is_safe": option["is_safe"],
        "score_delta": option["score_delta"],
        "feedback": option["feedback"],
        "next_step_id": option["next_step_id"],
    }