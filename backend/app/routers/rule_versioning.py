"""API router for scam rule-bundle versioning, shadow evaluation, and rollback."""

from fastapi import APIRouter, Depends, HTTPException
from app.security import Principal, get_current_principal
from pydantic import BaseModel, Field

from app.services.rule_versioning import rule_registry

router = APIRouter(prefix="/api/rules", tags=["rule-versioning"])


class RegisterBundleRequest(BaseModel):
    version: str = Field(..., min_length=1)
    weights: dict[str, int]
    threshold: int = Field(..., ge=1)


class VersionActionRequest(BaseModel):
    version: str = Field(..., min_length=1)
    min_f1: float = 0.8
    max_fpr: float = 0.2


@router.post("/bundles")
def create_rule_bundle(
    payload: RegisterBundleRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Register an immutable rule bundle."""
    try:
        b = rule_registry.register_bundle_authorized(
            principal, payload.version, payload.weights, payload.threshold
        )
        return {"version": b.version, "digest_sha256": b.digest_sha256}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/shadow-eval")
def shadow_evaluate_bundle(
    payload: VersionActionRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Run deterministic shadow evaluation on a candidate bundle."""
    try:
        return rule_registry.shadow_evaluate_authorized(principal, payload.version)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/promote")
def promote_bundle(
    payload: VersionActionRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Promote a candidate bundle if it passes F1 and FPR regression gates."""
    try:
        return rule_registry.promote_authorized(
            principal, payload.version,
            min_f1=payload.min_f1, max_fpr=payload.max_fpr,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/rollback")
def rollback_bundle(
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Atomically roll back to the previous active rule bundle."""
    try:
        return rule_registry.rollback_authorized(principal)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
