"""API router for durable public API key inventory, rotation grace windows, and revocation."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.api_key_inventory import api_key_inventory_service

router = APIRouter(prefix="/api/keys/inventory", tags=["API Key Inventory"])


class CreateApiKeyRequest(BaseModel):
    owner: str = Field(..., min_length=2, max_length=64)
    purpose: str = Field(..., min_length=4, max_length=256)
    scopes: list[str] = Field(..., min_length=1)
    ttl_days: int = Field(default=30, ge=1, le=90)


class RotateApiKeyRequest(BaseModel):
    grace_seconds: int = Field(default=3600, ge=0, le=7 * 24 * 3600)
    ttl_days: int = Field(default=30, ge=1, le=90)


class SweepKeysRequest(BaseModel):
    unused_ttl_days: int = Field(default=30, ge=1, le=365)


@router.post("")
def create_api_key(body: CreateApiKeyRequest, x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*")):
    try:
        return api_key_inventory_service.create_key(tenant_id=x_tenant_id, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def list_api_keys(x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*")):
    return {"keys": api_key_inventory_service.list_keys(tenant_id=x_tenant_id)}


@router.post("/sweep")
def sweep_stale_api_keys(
    body: SweepKeysRequest,
    x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*"),
    x_actor_id: str = Header(..., min_length=1, pattern=r".*\S.*"),
):
    """Revoke grace-expired, expired, and stale unused API keys for the tenant."""
    try:
        return api_key_inventory_service.sweep_expired_and_unused_keys(
            tenant_id=x_tenant_id,
            unused_ttl_days=body.unused_ttl_days,
            actor_id=x_actor_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/audit")
def list_api_key_audit(x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*"), limit: int = Query(default=100, ge=1, le=500)):
    return {"events": api_key_inventory_service.list_audit_events(tenant_id=x_tenant_id, limit=limit)}


@router.post("/{key_id}/rotate")
def rotate_api_key(
    key_id: str,
    body: RotateApiKeyRequest,
    x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*"),
    x_actor_id: str = Header(..., min_length=1, pattern=r".*\S.*"),
):
    try:
        return api_key_inventory_service.rotate_key(
            key_id=key_id,
            tenant_id=x_tenant_id,
            actor_id=x_actor_id,
            **body.model_dump(),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{key_id}/revoke")
def revoke_api_key(key_id: str, x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*"), x_actor_id: str = Header(..., min_length=1, pattern=r".*\S.*")):
    try:
        return api_key_inventory_service.revoke_key(key_id=key_id, tenant_id=x_tenant_id, actor_id=x_actor_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{key_id}/revoke-lineage")
def revoke_api_key_lineage(key_id: str, x_tenant_id: str = Header(..., min_length=1, pattern=r".*\S.*"), x_actor_id: str = Header(..., min_length=1, pattern=r".*\S.*")):
    try:
        return {
            "revoked": api_key_inventory_service.revoke_lineage(
                key_id=key_id,
                tenant_id=x_tenant_id,
                actor_id=x_actor_id,
            )
        }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


