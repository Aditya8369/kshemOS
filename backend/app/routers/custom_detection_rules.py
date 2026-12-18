"""Management API for configurable security detection rules."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, require_principal_roles
from app.services.custom_detection_rules import rule_engine

router = APIRouter(
    prefix="/api/security/detection-rules",
    tags=["custom-detection-rules"],
)

MANAGERS = ("admin", "commander", "command_officer")


class RuleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    match_type: str
    pattern: str
    indicator_type: str | None = None
    incident_categories: list[str] = Field(default_factory=list)
    target_indicators: list[str] = Field(default_factory=list)
    severity: str = "medium"
    confidence: float = Field(default=0.8, ge=0, le=1)
    priority: int = Field(default=100, ge=0, le=10000)
    enabled: bool = False


class RuleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    match_type: str | None = None
    pattern: str | None = None
    indicator_type: str | None = None
    incident_categories: list[str] | None = None
    target_indicators: list[str] | None = None
    severity: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    priority: int | None = Field(default=None, ge=0, le=10000)


class SampleRequest(BaseModel):
    sample: str = Field(min_length=1, max_length=20000)


class RollbackRequest(BaseModel):
    version: int = Field(ge=1)


def _actor(principal: Principal) -> str:
    return principal.officer_id or principal.subject or principal.role


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.get("")
def list_rules(
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    return {"rules": [r.model_dump() for r in rule_engine.list_rules()]}


@router.post("", status_code=201)
def create_rule(
    request: RuleCreateRequest,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        rule = rule_engine.create_rule(
            request.model_dump(), _actor(principal)
        )
        return rule.model_dump()
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.get("/{rule_id}")
def get_rule(
    rule_id: str,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return rule_engine.get_rule(rule_id).model_dump()
    except KeyError as exc:
        raise _error(exc) from exc


@router.patch("/{rule_id}")
def update_rule(
    rule_id: str,
    request: RuleUpdateRequest,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        rule = rule_engine.update_rule(
            rule_id,
            request.model_dump(exclude_unset=True),
            _actor(principal),
        )
        return rule.model_dump()
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.post("/{rule_id}/enable")
def enable_rule(
    rule_id: str,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return rule_engine.set_enabled(
            rule_id, True, _actor(principal)
        ).model_dump()
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.post("/{rule_id}/disable")
def disable_rule(
    rule_id: str,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return rule_engine.set_enabled(
            rule_id, False, _actor(principal)
        ).model_dump()
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.post("/{rule_id}/test")
def test_rule(
    rule_id: str,
    request: SampleRequest,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return rule_engine.test_rule(rule_id, request.sample)
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.get("/{rule_id}/history")
def rule_history(
    rule_id: str,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return {"history": rule_engine.get_history(rule_id)}
    except KeyError as exc:
        raise _error(exc) from exc


@router.post("/{rule_id}/rollback")
def rollback_rule(
    rule_id: str,
    request: RollbackRequest,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        return rule_engine.rollback(
            rule_id, request.version, _actor(principal)
        ).model_dump()
    except (ValueError, KeyError) as exc:
        raise _error(exc) from exc


@router.post("/evaluate")
def evaluate_rules(
    request: SampleRequest,
    principal: Principal = Depends(require_principal_roles(*MANAGERS)),
):
    try:
        matches = rule_engine.evaluate(request.sample)
        return {"triggered_rules": matches, "count": len(matches)}
    except ValueError as exc:
        raise _error(exc) from exc
