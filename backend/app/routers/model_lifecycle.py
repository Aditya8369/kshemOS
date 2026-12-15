"""Authenticated API router for model lifecycle governance, drift monitoring, and rollout."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.model_lifecycle import model_lifecycle_service

router = APIRouter(prefix="/api/models/lifecycle", tags=["Model Lifecycle Governance"])


class RegisterVersionRequest(BaseModel):
    model_id: str = Field(..., min_length=2, max_length=64)
    version: str = Field(..., min_length=1, max_length=32)
    task: str = Field(..., min_length=2, max_length=64)
    artifact_digest: str = Field(..., min_length=16, max_length=128)
    feature_schema: list[str] = Field(default_factory=list)
    owner: str = Field(..., min_length=2, max_length=64)


class RecordEvaluationRequest(BaseModel):
    dataset_id: str = Field(..., min_length=2, max_length=64)
    dataset_provenance: str = Field(..., min_length=2, max_length=128)
    sample_size: int = Field(..., ge=1)
    precision: float = Field(..., ge=0.0, le=1.0)
    recall: float = Field(..., ge=0.0, le=1.0)
    f1: float = Field(..., ge=0.0, le=1.0)
    calibration_error: float = Field(..., ge=0.0, le=1.0)
    confusion_counts: dict[str, int] = Field(default_factory=dict)


class RolloutRequest(BaseModel):
    canary_percent: int = Field(..., ge=0, le=100)


class RollbackRequest(BaseModel):
    task: str = Field(..., min_length=2, max_length=64)
    reason: str = Field(..., min_length=4, max_length=512)


@router.get("/versions")
def list_model_versions(task: str | None = None):
    return {"versions": model_lifecycle_service.list_versions(task=task)}


@router.post("/versions")
def register_model_version(body: RegisterVersionRequest):
    try:
        return model_lifecycle_service.register_version(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/versions/{model_id}/{version}/evaluate")
def evaluate_model_version(
    model_id: str,
    version: str,
    body: RecordEvaluationRequest,
    x_actor_id: str = Header(default="analyst"),
):
    try:
        return model_lifecycle_service.record_evaluation(
            model_id=model_id,
            version=version,
            actor=x_actor_id,
            **body.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/versions/{model_id}/{version}/approve")
def approve_model_version(
    model_id: str,
    version: str,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return model_lifecycle_service.approve_version(
            model_id=model_id,
            version=version,
            reviewer=x_actor_id,
            reviewer_role=x_actor_role,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/versions/{model_id}/{version}/rollout")
def configure_model_rollout(
    model_id: str,
    version: str,
    body: RolloutRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return model_lifecycle_service.configure_rollout(
            model_id=model_id,
            version=version,
            canary_percent=body.canary_percent,
            actor=x_actor_id,
            actor_role=x_actor_role,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/rollback")
def rollback_model(
    body: RollbackRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return model_lifecycle_service.rollback(
            task=body.task,
            operator=x_actor_id,
            operator_role=x_actor_role,
            reason=body.reason,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/audit")
def get_lifecycle_audit():
    return {"audit_log": model_lifecycle_service.list_audit_log()}
