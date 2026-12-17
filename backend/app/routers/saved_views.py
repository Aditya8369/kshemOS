"""API router for saved investigation views and reusable case filter presets."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.saved_views import saved_view_service

router = APIRouter(prefix="/api/incidents/views", tags=["Saved Investigation Views"])


class CreateSavedViewRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scope: str = Field(default="personal")
    team_id: str | None = Field(default=None, max_length=64)
    filters: dict = Field(default_factory=dict)


class UpdateSavedViewRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    filters: dict | None = Field(default=None)


@router.post("")
def create_saved_view(
    body: CreateSavedViewRequest,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return saved_view_service.create_view(tenant_id=x_tenant_id, owner=x_actor_id, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_saved_views(
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
    x_team_ids: str = Header(default=""),
):
    teams = {t.strip() for t in x_team_ids.split(",") if t.strip()}
    return {"views": saved_view_service.list_views(tenant_id=x_tenant_id, actor=x_actor_id, team_ids=teams)}


@router.patch("/{view_id}")
def update_saved_view(
    view_id: str,
    body: UpdateSavedViewRequest,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return saved_view_service.update_view(
            view_id=view_id,
            tenant_id=x_tenant_id,
            actor=x_actor_id,
            **body.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{view_id}")
def delete_saved_view(
    view_id: str,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return saved_view_service.delete_view(view_id=view_id, tenant_id=x_tenant_id, actor=x_actor_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
