"""Tests for isolated incident workflow simulation."""

import copy

import pytest

from app.services.workflow_simulation import (
    WorkflowSimulationError,
    run_workflow_simulation,
)


@pytest.fixture
def scenario():
    return {
        "scenario_id": "incident-recovery-001",
        "steps": [
            {"name": "create", "state": "new"},
            {"name": "assign", "state": "assigned"},
            {"name": "investigate", "state": "investigating"},
            {"name": "resolve", "state": "resolved"},
        ],
    }


def test_workflow_completes_deterministically(scenario):
    first = run_workflow_simulation(scenario)
    second = run_workflow_simulation(scenario)

    assert first == second
    assert first["status"] == "completed"
    assert first["completed_steps"] == 4
    assert first["final_state"] == "resolved"


@pytest.mark.parametrize("failure_type", ["api", "database", "transition"])
def test_transient_failures_recover_on_retry(scenario, failure_type):
    result = run_workflow_simulation(
        scenario,
        failure_injections=[
            {"step": "assign", "type": failure_type},
        ],
        max_retries=1,
    )

    assert result["status"] == "recovered"
    assert result["recovered"] is True
    assert result["completed_steps"] == 4
    assert result["final_state"] == "resolved"
    assert result["failure_injections_consumed"] == 1


def test_workflow_stops_when_retry_limit_is_exceeded(scenario):
    result = run_workflow_simulation(
        scenario,
        failure_injections=[
            {"step": "investigate", "type": "database"},
        ],
        max_retries=0,
    )

    assert result["status"] == "failed"
    assert result["failed_step"] == "investigate"
    assert result["completed_step_names"] == ["create", "assign"]
    assert result["remaining_steps"] == ["investigate", "resolve"]


def test_failure_injection_does_not_mutate_scenario(scenario):
    original = copy.deepcopy(scenario)

    run_workflow_simulation(
        scenario,
        failure_injections=[
            {"step": "resolve", "type": "api"},
        ],
    )

    assert scenario == original


def test_invalid_failure_injection_is_rejected(scenario):
    with pytest.raises(WorkflowSimulationError):
        run_workflow_simulation(
            scenario,
            failure_injections=[
                {"step": "assign", "type": "unknown"},
            ],
        )


def test_invalid_retry_limit_is_rejected(scenario):
    with pytest.raises(WorkflowSimulationError):
        run_workflow_simulation(scenario, max_retries=-1)


def test_repeated_simulation_does_not_share_failure_state(scenario):
    injections = [{"step": "assign", "type": "api"}]

    first = run_workflow_simulation(
        scenario, failure_injections=injections
    )
    second = run_workflow_simulation(
        scenario, failure_injections=injections
    )

    assert first == second
    assert first["status"] == "recovered"
