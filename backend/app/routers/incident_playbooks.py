"""API endpoints for incident response playbook workflows."""

from copy import deepcopy

"""Authorized API for incident response playbooks."""


from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import security
from app.security import Principal, get_current_principal, require_incident_scope
from app.services import incidents, incident_playbooks as playbooks
from app.services.playbook_branching_engine import (
    evaluate_playbook_branches,
    record_step_execution_audit,
)

router = APIRouter(prefix="/api/incidents", tags=["Incident Response Playbooks"])


class AssignmentRequest(BaseModel):
    assignee: str = Field(..., min_length=1, max_length=120)


def _actor(principal):
    return principal.officer_id or principal.subject


def _get_workflow(incident_id, principal):
    incident = incidents.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_incident_scope(principal, incident)

    workflow = incident.get("response_workflow")
    if workflow is None:
        raise HTTPException(status_code=404, detail="No response workflow exists")
    return incident, deepcopy(workflow)


def _save(incident_id, workflow):
    result = incidents.merge_crdt_fields(
        incident_id,
        direct_changes={},
        extra_fields={"response_workflow": workflow},
        conflicts=[],
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return result["response_workflow"]


def _transition_error(exc):
    if isinstance(exc, KeyError):
        raise HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc))
    raise HTTPException(status_code=409, detail=str(exc))


@router.get("/playbooks")
def list_playbooks(principal: Principal = Depends(get_current_principal)):
    return {
        "version": playbooks.PLAYBOOK_VERSION,
        "playbooks": [
            {
                "id": key,
                "name": value["name"],
                "steps": value["steps"],
            }
            for key, value in playbooks.PLAYBOOKS.items()
        ],
    }


@router.post("/{incident_id}/workflow", status_code=201)
def start_workflow(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
):
    if not security.has_permission(principal, "incidents", "update"):
        raise HTTPException(status_code=403, detail="Access forbidden")

    incident = incidents.get_incident(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_incident_scope(principal, incident)

    if incident.get("response_workflow"):
        raise HTTPException(status_code=409, detail="Workflow already exists")

    workflow = playbooks.create_workflow(incident, _actor(principal))
    if workflow is None:
        raise HTTPException(
            status_code=422,
            detail="No matching playbook; incident remains on the standard response path",
        )

    return _save(incident_id, workflow)


@router.get("/{incident_id}/workflow")
def get_workflow(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _, workflow = _get_workflow(incident_id, principal)
    return {**workflow, "progress": playbooks.progress(workflow)}


@router.patch("/{incident_id}/workflow/steps/{step_id}/assign")
def assign_task(
    incident_id: str,
    step_id: str,
    payload: AssignmentRequest,
    principal: Principal = Depends(get_current_principal),
):
    if principal.role not in ("admin", "commander", "command_officer", "supervisor"):
        raise HTTPException(status_code=403, detail="Only supervisors and commanders can assign tasks")

    _, workflow = _get_workflow(incident_id, principal)
    try:
        playbooks.assign_step(workflow, step_id, payload.assignee, _actor(principal))
        return _save(incident_id, workflow)
    except (KeyError, ValueError, PermissionError) as exc:
        _transition_error(exc)


@router.post("/{incident_id}/workflow/steps/{step_id}/approve")
def approve_task(
    incident_id: str,
    step_id: str,
    principal: Principal = Depends(get_current_principal),
):
    if principal.role not in ("admin", "commander", "command_officer", "supervisor"):
        raise HTTPException(status_code=403, detail="Approval requires supervisor or commander privileges")

    _, workflow = _get_workflow(incident_id, principal)
    try:
        playbooks.approve_step(workflow, step_id, _actor(principal))
        return _save(incident_id, workflow)
    except (KeyError, ValueError, PermissionError) as exc:
        _transition_error(exc)


@router.post("/{incident_id}/workflow/steps/{step_id}/complete")
def complete_task(
    incident_id: str,
    step_id: str,
    principal: Principal = Depends(get_current_principal),
):
    if not security.has_permission(principal, "incidents", "update"):
        raise HTTPException(status_code=403, detail="Access forbidden")

    _, workflow = _get_workflow(incident_id, principal)
    try:
        playbooks.complete_step(workflow, step_id, _actor(principal))
        return _save(incident_id, workflow)
    except (KeyError, ValueError, PermissionError) as exc:
        _transition_error(exc)


@router.post("/{incident_id}/workflow/{action}")
def control_workflow(
    incident_id: str,
    action: str,
    principal: Principal = Depends(get_current_principal),
):
    if principal.role not in ("admin", "commander", "command_officer", "supervisor"):
        raise HTTPException(status_code=403, detail="Workflow control requires supervisor privileges")
    if action not in ("pause", "resume"):
        raise HTTPException(status_code=404, detail="Unknown workflow action")

    _, workflow = _get_workflow(incident_id, principal)
    try:
        playbooks.set_workflow_status(
            workflow, "paused" if action == "pause" else "active", _actor(principal)
        )
        return _save(incident_id, workflow)
    except (KeyError, ValueError, PermissionError) as exc:
        _transition_error(exc)

from app.security import Principal, get_current_principal, has_permission
from app.services import incident_playbooks as service

management_router = APIRouter(
    prefix="/api/incident-playbooks",
    tags=["Incident Response Playbooks"],
)


class PlaybookRequest(BaseModel):
    incident_id: str = Field(..., min_length=1, max_length=128)
    title: str = Field(..., min_length=3, max_length=120)
    steps: list[dict] = Field(..., min_length=1, max_length=30)


class VersionRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    steps: list[dict] = Field(..., min_length=1, max_length=30)


class ApprovalRequest(BaseModel):
    step_id: str = Field(..., min_length=1, max_length=80)
    decision: str


class StepAssignmentRequest(BaseModel):
    step_id: str = Field(..., min_length=1, max_length=80)
    assignee: str = Field(..., min_length=1, max_length=128)


class StepSkipRequest(BaseModel):
    step_id: str = Field(..., min_length=1, max_length=80)
    explanation: str = Field(..., min_length=1, max_length=1000)


def _authorize(principal, action="read"):
    if not has_permission(principal, "incidents", action):
        raise HTTPException(status_code=403, detail="Access forbidden")


def _translate(exc):
    if isinstance(exc, service.NotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, service.Conflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, service.Invalid):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="Playbook operation failed")


@management_router.post("", status_code=201)
def create_playbook(
    payload: PlaybookRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.create_playbook(
            principal, payload.incident_id, payload.title, payload.steps
        )
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.get("/{playbook_id}")
def get_playbook(
    playbook_id: str,
    version: int | None = None,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return service.get_playbook(principal, playbook_id, version)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/{playbook_id}/versions", status_code=201)
def create_version(
    playbook_id: str,
    payload: VersionRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.create_version(
            principal, playbook_id, payload.title, payload.steps
        )
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/{playbook_id}/dry-run")
def dry_run(
    playbook_id: str,
    version: int | None = None,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return service.dry_run(principal, playbook_id, version)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/{playbook_id}/executions", status_code=201)
def start_execution(
    playbook_id: str,
    version: int | None = None,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.start_execution(principal, playbook_id, version)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.get("/executions/{execution_id}")
def get_execution(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return service.get_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/executions/{execution_id}/approve")
def approve(
    execution_id: str,
    payload: ApprovalRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.approve_execution_step(
            principal, execution_id, payload.step_id, payload.decision
        )
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/executions/{execution_id}/resume")
def resume(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.resume_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/executions/{execution_id}/pause")
def pause(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.pause_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/executions/{execution_id}/cancel")
def cancel(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.cancel_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc



@management_router.patch("/executions/{execution_id}/steps/assign")
def assign_step(
    execution_id: str,
    payload: StepAssignmentRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.assign_execution_step(
            principal, execution_id, payload.step_id, payload.assignee
        )
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/executions/{execution_id}/steps/skip")
def skip_step(
    execution_id: str,
    payload: StepSkipRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.skip_execution_step(
            principal, execution_id, payload.step_id, payload.explanation
        )
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.get("/executions/{execution_id}/export")
def export_execution(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return service.export_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@management_router.post("/evaluate-branch")
def evaluate_branch(
    payload: dict,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return evaluate_playbook_branches(
            incident=payload.get("incident") or {},
            rules=payload.get("rules"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@management_router.post("/executions/{execution_id}/steps/audit")
def audit_execution_step(
    execution_id: str,
    payload: dict,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    audit_log: list[dict] = []
    try:
        entry = record_step_execution_audit(
            audit_log,
            execution_id=execution_id,
            step_id=str(payload.get("step_id") or ""),
            actor_id=_actor(principal),
            status=str(payload.get("status") or ""),
            notes=str(payload.get("notes") or ""),
        )
        return {"recorded": True, "audit_entry": entry}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
