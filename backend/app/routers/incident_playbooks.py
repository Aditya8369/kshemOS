"""Authorized API for incident response playbooks."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal, has_permission
from app.services import incident_playbooks as service

router = APIRouter(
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


@router.post("", status_code=201)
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


@router.get("/{playbook_id}")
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


@router.post("/{playbook_id}/versions", status_code=201)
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


@router.post("/{playbook_id}/dry-run")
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


@router.post("/{playbook_id}/executions", status_code=201)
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


@router.get("/executions/{execution_id}")
def get_execution(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal)
    try:
        return service.get_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@router.post("/executions/{execution_id}/approve")
def approve(
    execution_id: str,
    payload: ApprovalRequest,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.approve_step(
            principal, execution_id, payload.step_id, payload.decision
        )
    except Exception as exc:
        raise _translate(exc) from exc


@router.post("/executions/{execution_id}/resume")
def resume(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.resume_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@router.post("/executions/{execution_id}/pause")
def pause(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.pause_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc


@router.post("/executions/{execution_id}/cancel")
def cancel(
    execution_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _authorize(principal, "update")
    try:
        return service.cancel_execution(principal, execution_id)
    except Exception as exc:
        raise _translate(exc) from exc
