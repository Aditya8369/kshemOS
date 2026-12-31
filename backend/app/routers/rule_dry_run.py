"""API router for detection rule dry-run previews and before/after impact comparisons."""
from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.services.rule_dry_run import rule_dry_run_service
from app.services.sandboxed_rule_ast import UnsafeRuleError, diff_rule_expressions

router = APIRouter(prefix="/api/rules/dry-run", tags=["Rule Dry-Run Preview"])


class DryRunPreviewRequest(BaseModel):
    rule_id: str = Field(..., min_length=2, max_length=64)
    baseline_version: str = Field(..., min_length=1, max_length=32)
    draft_version: str = Field(..., min_length=1, max_length=32)
    baseline_spec: dict = Field(...)
    draft_spec: dict = Field(...)
    samples: list[dict] = Field(default_factory=list, max_length=200)


@router.post("")
def create_dry_run_preview(
    body: DryRunPreviewRequest,
    x_actor_id: str = Header(...),
    x_actor_role: str = Header(...),
):
    try:
        return rule_dry_run_service.run_preview(
            actor=x_actor_id,
            actor_role=x_actor_role,
            **body.model_dump(),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{preview_id}")
def get_dry_run_preview(preview_id: str, severity: str | None = None):
    try:
        return rule_dry_run_service.get_preview(preview_id=preview_id, severity=severity)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{preview_id}/cancel")
def cancel_dry_run_preview(preview_id: str, x_actor_id: str = Header(...)):
    try:
        return rule_dry_run_service.cancel_preview(preview_id=preview_id, actor=x_actor_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class AstDiffRequest(BaseModel):
    active_expression: str = Field(..., min_length=1, max_length=500)
    candidate_expression: str = Field(..., min_length=1, max_length=500)
    corpus: list[dict] = Field(default_factory=list, max_length=200)


@router.post("/ast-diff")
def run_sandboxed_ast_diff(body: AstDiffRequest):
    """Evaluate active vs candidate sandboxed AST rules and return classification deltas."""
    try:
        return diff_rule_expressions(
            active_expression=body.active_expression,
            candidate_expression=body.candidate_expression,
            corpus=body.corpus,
        )
    except UnsafeRuleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
