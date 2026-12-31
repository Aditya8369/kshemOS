"""Operator-only API router for cross-store disaster recovery and verified restore drills."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.disaster_recovery import disaster_recovery_service

router = APIRouter(prefix="/api/recovery", tags=["Disaster Recovery"])


class CreateBackupRequest(BaseModel):
    store_id: str = Field(..., min_length=2, max_length=64)
    schema_version: str = Field(..., min_length=1, max_length=32)
    dependencies: list[str] = Field(default_factory=list)
    record_count: int = Field(..., ge=0)
    payload_digest_input: dict = Field(default_factory=dict)


class RestorePlanRequest(BaseModel):
    backup_ids: list[str] = Field(..., min_length=1)


class ExecuteRestoreRequest(RestorePlanRequest):
    approved_by: str = Field(..., min_length=2, max_length=64)


class VerifyChecksumRequest(BaseModel):
    payload_digest_input: dict = Field(default_factory=dict)


class RestoreDrillRequest(RestorePlanRequest):
    payload_inputs: dict[str, dict] = Field(default_factory=dict)
    expected_record_counts: dict[str, int] = Field(default_factory=dict)


@router.post("/backups")
def create_backup(
    body: CreateBackupRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return disaster_recovery_service.create_backup_manifest(
            actor_id=x_actor_id,
            actor_role=x_actor_role,
            **body.model_dump(),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/plan")
def plan_restore(body: RestorePlanRequest):
    try:
        return disaster_recovery_service.plan_restore(backup_ids=body.backup_ids)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/execute")
def execute_restore(
    body: ExecuteRestoreRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return disaster_recovery_service.execute_isolated_restore(
            backup_ids=body.backup_ids,
            operator_id=x_actor_id,
            operator_role=x_actor_role,
            approved_by=body.approved_by,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backups/{backup_id}/verify")
def verify_backup(backup_id: str, body: VerifyChecksumRequest):
    try:
        return disaster_recovery_service.verify_backup_checksum(
            backup_id=backup_id,
            payload_digest_input=body.payload_digest_input,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/drill")
def run_restore_drill(
    body: RestoreDrillRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return disaster_recovery_service.run_restore_drill(
            backup_ids=body.backup_ids,
            payload_inputs=body.payload_inputs,
            expected_record_counts=body.expected_record_counts or None,
            operator_id=x_actor_id,
            operator_role=x_actor_role,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
