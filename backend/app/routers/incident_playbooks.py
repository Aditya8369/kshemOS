"""API endpoints for incident response playbook workflows."""

from copy import deepcopy

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import security
from app.security import Principal, get_current_principal, require_incident_scope
from app.services import incidents, incident_playbooks as playbooks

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
