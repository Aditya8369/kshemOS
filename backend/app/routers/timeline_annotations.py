"""API router for incident timeline annotations and bookmarks."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.timeline_annotations import AnnotationConflictError, timeline_annotation_service

router = APIRouter(prefix="/api/incidents/{incident_id}/annotations", tags=["Incident Timeline Annotations"])


class CreateAnnotationRequest(BaseModel):
    event_ref: str | None = Field(default=None, max_length=128)
    timestamp_iso: str = Field(..., min_length=10, max_length=64)
    category: str = Field(default="observation")
    visibility: str = Field(default="team")
    note: str = Field(..., min_length=1, max_length=1000)
    bookmarked: bool = Field(default=False)


class UpdateAnnotationRequest(BaseModel):
    note: str | None = Field(default=None, min_length=1, max_length=1000)
    category: str | None = Field(default=None)
    bookmarked: bool | None = Field(default=None)
    expected_version: int | None = Field(default=None, ge=1)


@router.post("")
def create_annotation(
    incident_id: str,
    body: CreateAnnotationRequest,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return timeline_annotation_service.create_annotation(
            tenant_id=x_tenant_id,
            incident_id=incident_id,
            creator=x_actor_id,
            **body.model_dump(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_annotations(
    incident_id: str,
    category: str | None = None,
    creator: str | None = None,
    bookmarked_only: bool = False,
    offset: int = 0,
    limit: int = 50,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    return timeline_annotation_service.list_annotations(
        tenant_id=x_tenant_id,
        incident_id=incident_id,
        viewer=x_actor_id,
        category=category,
        creator=creator,
        bookmarked_only=bookmarked_only,
        offset=max(0, offset),
        limit=min(200, max(1, limit)),
    )


@router.patch("/{annotation_id}")
def update_annotation(
    incident_id: str,
    annotation_id: str,
    body: UpdateAnnotationRequest,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return timeline_annotation_service.update_annotation(
            annotation_id=annotation_id,
            tenant_id=x_tenant_id,
            actor=x_actor_id,
            **body.model_dump(),
        )
    except AnnotationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{annotation_id}")
def delete_annotation(
    incident_id: str,
    annotation_id: str,
    x_tenant_id: str = Header(...),
    x_actor_id: str = Header(...),
):
    try:
        return timeline_annotation_service.delete_annotation(
            annotation_id=annotation_id,
            tenant_id=x_tenant_id,
            actor=x_actor_id,
        )
    except AnnotationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
