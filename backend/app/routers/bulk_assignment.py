"""API router for bulk incident assignment with dry-run preview and idempotency."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.bulk_assignment import PreviewStaleError, bulk_assignment_service

router = APIRouter(prefix="/api/incidents/bulk-assign", tags=["Bulk Incident Assignment"])


class BulkAssignPreviewRequest(BaseModel):
    incident_ids: list[str] = Field(..., min_length=1, max_length=100)
    target_responder: str = Field(..., min_length=2, max_length=64)


class BulkAssignApplyRequest(BulkAssignPreviewRequest):
    idempotency_key: str = Field(..., min_length=4, max_length=128)
    preview_token: str | None = None
    mode: str = "BEST_EFFORT"


@router.post("/preview")
def preview_bulk_assign(
    body: BulkAssignPreviewRequest,
    x_tenant_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return bulk_assignment_service.preview(
            tenant_id=x_tenant_id,
            incident_ids=body.incident_ids,
            target_responder=body.target_responder,
            actor_role=x_actor_role,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/apply")
def apply_bulk_assign(
    body: BulkAssignApplyRequest,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return bulk_assignment_service.apply(
            tenant_id=x_tenant_id,
            incident_ids=body.incident_ids,
            target_responder=body.target_responder,
            idempotency_key=body.idempotency_key,
            actor_id=x_actor_id,
            actor_role=x_actor_role,
            preview_token=body.preview_token,
            mode=body.mode,
        )
    except PreviewStaleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
