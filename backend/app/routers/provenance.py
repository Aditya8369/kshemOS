from __future__ import annotations

import json
import os
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.services import provenance as service

router = APIRouter(prefix="/api/provenance", tags=["Forensic Provenance"])
bearer = HTTPBearer(auto_error=False)


def require_provenance_analyst(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    if credentials is None:
        raise HTTPException(401, "Bearer authentication required")

    raw = os.getenv("PROVENANCE_ANALYST_TOKENS", "")
    if not raw:
        raise HTTPException(503, "Provenance authentication is not configured")
    try:
        token_map = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(503, "Invalid provenance token configuration")

    if not isinstance(token_map, dict):
        raise HTTPException(503, "Token configuration must be a JSON object")

    for token, identity in token_map.items():
        if (
            isinstance(token, str)
            and len(token) >= 32
            and isinstance(identity, dict)
            and isinstance(identity.get("actor_id"), str)
            and identity["actor_id"].strip()
            and secrets.compare_digest(
                credentials.credentials.encode(),
                token.encode(),
            )
        ):
            return identity

    raise HTTPException(401, "Invalid provenance credentials")


def authorize_case(case_id: str, identity: dict) -> str:
    allowed = identity.get("case_ids", [])
    if not isinstance(allowed, list) or (
        "*" not in allowed and case_id not in allowed
    ):
        raise HTTPException(403, "Not authorized for this case")
    return identity["actor_id"]


def handle_error(exc: Exception):
    raise HTTPException(400, str(exc))


class ArtifactRequest(BaseModel):
    case_id: str
    artifact_type: str
    content_hash: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    parent_ids: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)


class RunRequest(BaseModel):
    case_id: str
    tool_name: str
    tool_version: str
    config: dict = Field(default_factory=dict)
    input_artifact_ids: list[str] = Field(default_factory=list)
    output_artifact_ids: list[str] = Field(default_factory=list)
    status: str = "completed"
    error: str | None = None


@router.post("/artifacts", status_code=201)
def create_artifact(
    body: ArtifactRequest,
    identity: dict = Depends(require_provenance_analyst),
):
    actor = authorize_case(body.case_id, identity)
    try:
        return service.create_artifact(
            case_id=body.case_id,
            artifact_type=body.artifact_type,
            content_hash=body.content_hash,
            parent_ids=body.parent_ids,
            metadata=body.metadata,
            actor=actor,
        )
    except ValueError as exc:
        handle_error(exc)


@router.post("/runs", status_code=201)
def create_run(
    body: RunRequest,
    identity: dict = Depends(require_provenance_analyst),
):
    actor = authorize_case(body.case_id, identity)
    try:
        return service.create_run(
            case_id=body.case_id,
            tool_name=body.tool_name,
            tool_version=body.tool_version,
            config=body.config,
            input_ids=body.input_artifact_ids,
            output_ids=body.output_artifact_ids,
            status=body.status,
            error=body.error,
            actor=actor,
        )
    except ValueError as exc:
        handle_error(exc)


@router.get("/graph/{case_id}")
def graph(
    case_id: str,
    artifact_id: str | None = None,
    identity: dict = Depends(require_provenance_analyst),
):
    authorize_case(case_id, identity)
    try:
        return service.get_graph(case_id, artifact_id)
    except ValueError as exc:
        handle_error(exc)


@router.get("/artifacts/{artifact_id}/lineage")
def lineage(
    artifact_id: str,
    case_id: str,
    direction: str = Query("upstream"),
    limit: int = Query(100, ge=1, le=500),
    identity: dict = Depends(require_provenance_analyst),
):
    authorize_case(case_id, identity)
    try:
        return {
            "artifact_id": artifact_id,
            "direction": direction,
            "items": service.traverse(artifact_id, direction, case_id, limit),
        }
    except ValueError as exc:
        handle_error(exc)


@router.get("/manifest/{case_id}")
def manifest(
    case_id: str,
    identity: dict = Depends(require_provenance_analyst),
):
    authorize_case(case_id, identity)
    return service.export_manifest(case_id)


@router.get("/events/{case_id}")
def events(
    case_id: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    identity: dict = Depends(require_provenance_analyst),
):
    authorize_case(case_id, identity)
    try:
        return service.list_events(case_id, offset, limit)
    except ValueError as exc:
        handle_error(exc)


@router.get("/verify")
def verify(
    identity: dict = Depends(require_provenance_analyst),
):
    return service.verify_ledger()
