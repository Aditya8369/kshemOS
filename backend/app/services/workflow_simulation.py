"""Isolated, deterministic incident workflow simulation and failure injection."""

from __future__ import annotations

import copy
from typing import Any


FAILURE_TYPES = {"api", "database", "transition"}


class WorkflowSimulationError(ValueError):
    """Raised when a workflow scenario is invalid."""


def run_workflow_simulation(
    scenario: dict[str, Any],
    *,
    failure_injections: list[dict[str, Any]] | None = None,
    max_retries: int = 1,
) -> dict[str, Any]:
    """Execute a deterministic workflow against isolated in-memory state.

    Each failure injection is consumed once, allowing retry and recovery
    behavior to be verified without touching production incident storage.
    """
    if not isinstance(scenario, dict):
        raise WorkflowSimulationError("Scenario must be an object.")

    scenario_id = str(scenario.get("scenario_id", "")).strip()
    steps = scenario.get("steps")

    if not scenario_id:
        raise WorkflowSimulationError("scenario_id is required.")
    if not isinstance(steps, list) or not steps:
        raise WorkflowSimulationError("At least one workflow step is required.")
    if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
        raise WorkflowSimulationError("max_retries must be a non-negative integer.")

    normalized_steps = []
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or not str(step.get("name", "")).strip():
            raise WorkflowSimulationError(f"Step {index} requires a name.")
        normalized_steps.append({
            "name": str(step["name"]).strip(),
            "state": str(step.get("state", f"step_{index + 1}")).strip(),
        })

    injections = copy.deepcopy(failure_injections or [])
    for injection in injections:
        if not isinstance(injection, dict):
            raise WorkflowSimulationError("Each failure injection must be an object.")
        if injection.get("type") not in FAILURE_TYPES:
            raise WorkflowSimulationError("Unsupported failure injection type.")
        if injection.get("step") not in {
            step["name"] for step in normalized_steps
        }:
            raise WorkflowSimulationError("Failure injection references an unknown step.")

    # All state below belongs exclusively to this simulation.
    pending = list(injections)
    completed = []
    timeline = []
    current_state = "new"
    failed = False

    for index, step in enumerate(normalized_steps):
        attempts = 0
        recovered = False

        while True:
            attempts += 1
            matching = next(
                (
                    item for item in pending
                    if item["step"] == step["name"]
                ),
                None,
            )

            if matching is not None:
                pending.remove(matching)
                failure_type = matching["type"]
                timeline.append({
                    "step": step["name"],
                    "attempt": attempts,
                    "event": "failure_injected",
                    "failure_type": failure_type,
                    "state": current_state,
                })

                if attempts <= max_retries:
                    timeline.append({
                        "step": step["name"],
                        "attempt": attempts,
                        "event": "retry_scheduled",
                        "failure_type": failure_type,
                        "state": current_state,
                    })
                    continue

                failed = True
                timeline.append({
                    "step": step["name"],
                    "attempt": attempts,
                    "event": "step_failed",
                    "failure_type": failure_type,
                    "state": current_state,
                })
                break

            current_state = step["state"]
            completed.append(step["name"])
            recovered = attempts > 1
            timeline.append({
                "step": step["name"],
                "attempt": attempts,
                "event": "step_completed",
                "state": current_state,
                "recovered": recovered,
            })
            break

        if failed:
            break

    status = "failed" if failed else "recovered" if any(
        item.get("recovered") for item in timeline
    ) else "completed"

    return {
        "scenario_id": scenario_id,
        "status": status,
        "total_steps": len(normalized_steps),
        "completed_steps": len(completed),
        "failed_step": (
            timeline[-1]["step"] if failed else None
        ),
        "final_state": current_state,
        "recovered": status == "recovered",
        "execution_timeline": timeline,
        "completed_step_names": completed,
        "remaining_steps": [
            step["name"] for step in normalized_steps
            if step["name"] not in completed
        ],
        "failure_injections_consumed": len(injections) - len(pending),
    }
