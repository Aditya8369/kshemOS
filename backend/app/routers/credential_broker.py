"""Backend-only tenant-scoped integration credential broker."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select

from app.security import Principal, get_current_principal
from app.services.credential_broker import (
    audit,
    ephemeral_token_broker,
    get_secret_provider,
    require_service,
    require_tenant,
    validate_replacement,
)
from app.services.credential_broker_models import IntegrationCredential
from app.services.persistence import get_session

router = APIRouter(prefix="/api/v1/integration-credentials", tags=["Integration Credential Broker"])


class CredentialCreate(BaseModel):
    provider: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    environment: Literal["development", "staging", "production"]
    purpose: str = Field(min_length=2, max_length=100)
    secret: SecretStr
    expires_at: datetime | None = None


class CredentialRotate(BaseModel):
    secret: SecretStr
    expires_at: datetime | None = None


class MintTokenRequest(BaseModel):
    requested_scopes: list[str] = Field(..., min_length=1)
    allowed_scopes: list[str] = Field(default_factory=lambda: ["incidents:read", "evidence:read"])
    ttl_seconds: int = Field(default=300, ge=1)


class VerifyTokenRequest(BaseModel):
    token: str = Field(..., min_length=1)


@router.post("/tokens/mint", status_code=status.HTTP_201_CREATED)
def mint_ephemeral_token(payload: MintTokenRequest, principal: Principal = Depends(get_current_principal)):
    try:
        return ephemeral_token_broker.mint(
            subject=principal.subject,
            allowed_scopes=payload.allowed_scopes,
            requested_scopes=payload.requested_scopes,
            ttl_seconds=payload.ttl_seconds,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/tokens/verify")
def verify_ephemeral_token(payload: VerifyTokenRequest):
    try:
        claims = ephemeral_token_broker.verify(payload.token)
        return {"valid": True, "claims": claims}
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@router.post("/tokens/{jti}/revoke")
def revoke_ephemeral_token(jti: str, principal: Principal = Depends(get_current_principal)):
    return ephemeral_token_broker.revoke(jti, actor=principal.subject)


def _metadata(row: IntegrationCredential) -> dict:
    display_status = row.status
    if row.status == "active" and row.expires_at and row.expires_at <= datetime.now(timezone.utc) + timedelta(days=7):
        display_status = "rotation-due"
    return {
        "id": row.id, "provider": row.provider, "environment": row.environment,
        "purpose": row.purpose, "calling_service": row.calling_service,
        "version": row.version, "status": display_status,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_credential(payload: CredentialCreate, principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    service = require_service(principal)
    secret_value = payload.secret.get_secret_value()
    validate_replacement(payload.provider, secret_value)
    secret_ref = uuid.uuid4().hex
    credential_id = uuid.uuid4().hex
    provider = get_secret_provider()
    try:
        provider.put(secret_ref, secret_value)
    except Exception:
        raise HTTPException(status_code=503, detail="Credential secret storage is unavailable") from None
    now = datetime.now(timezone.utc)
    with get_session() as session:
        row = IntegrationCredential(
            id=credential_id, tenant_id=tenant_id, provider=payload.provider.lower(),
            environment=payload.environment, purpose=payload.purpose,
            calling_service=service, secret_ref=secret_ref, version=1,
            status="active", expires_at=payload.expires_at,
            created_by=principal.subject, created_at=now, updated_at=now,
        )
        session.add(row)
        audit(session, tenant_id=tenant_id, actor=principal.subject, action="create",
              outcome="success", credential_id=credential_id, calling_service=service)
        session.commit()
        return _metadata(row)


@router.get("")
def list_credentials(principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    with get_session() as session:
        rows = session.execute(
            select(IntegrationCredential).where(IntegrationCredential.tenant_id == tenant_id)
            .order_by(IntegrationCredential.created_at.desc())
        ).scalars().all()
        return [_metadata(row) for row in rows]


@router.get("/{credential_id}")
def get_credential(credential_id: str, principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    with get_session() as session:
        row = session.execute(select(IntegrationCredential).where(
            IntegrationCredential.id == credential_id,
            IntegrationCredential.tenant_id == tenant_id,
        )).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Credential not found")
        return _metadata(row)


@router.get("/audit/events")
def list_audit_events(principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    if principal.role not in {"admin", "supervisor", "commander"}:
        raise HTTPException(status_code=403, detail="Audit access forbidden")
    from app.services.credential_broker_models import CredentialAuditEvent
    with get_session() as session:
        rows = session.execute(
            select(CredentialAuditEvent).where(CredentialAuditEvent.tenant_id == tenant_id)
            .order_by(CredentialAuditEvent.created_at.desc()).limit(200)
        ).scalars().all()
        return [{
            "id": row.id, "credential_id": row.credential_id, "actor": row.actor,
            "calling_service": row.calling_service, "action": row.action,
            "outcome": row.outcome, "reason_code": row.reason_code,
            "created_at": row.created_at.isoformat(),
        } for row in rows]


@router.post("/{credential_id}/resolve")
def resolve_credential(credential_id: str, principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    service = require_service(principal)
    if principal.role == "citizen":
        raise HTTPException(status_code=403, detail="Backend service identity required")
    now = datetime.now(timezone.utc)
    with get_session() as session:
        row = session.execute(select(IntegrationCredential).where(
            IntegrationCredential.id == credential_id,
            IntegrationCredential.tenant_id == tenant_id,
            IntegrationCredential.calling_service == service,
        )).scalar_one_or_none()
        if row is not None and row.status == "active" and row.expires_at and row.expires_at <= now:
            row.status = "expired"
        if row is None or row.status != "active":
            audit(session, tenant_id=tenant_id, actor=principal.subject, action="resolve",
                  outcome="denied", credential_id=credential_id, calling_service=service,
                  reason_code="not_active_or_out_of_scope")
            session.commit()
            raise HTTPException(status_code=404, detail="Credential unavailable")
        secret_ref = row.secret_ref
        audit(session, tenant_id=tenant_id, actor=principal.subject, action="resolve",
              outcome="success", credential_id=credential_id, calling_service=service)
        session.commit()
    try:
        value = get_secret_provider().get(secret_ref)
    except Exception:
        raise HTTPException(status_code=503, detail="Credential secret storage is unavailable") from None
    # This route is intended for authenticated backend services only. No browser role
    # is allowed to resolve; callers must carry a service identity in trusted claims.
    return {"credential": value}


@router.post("/{credential_id}/rotate", status_code=status.HTTP_202_ACCEPTED)
def rotate_credential(credential_id: str, payload: CredentialRotate,
                      principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    service = require_service(principal)
    with get_session() as session:
        old = session.execute(select(IntegrationCredential).where(
            IntegrationCredential.id == credential_id,
            IntegrationCredential.tenant_id == tenant_id,
            IntegrationCredential.calling_service == service,
        )).scalar_one_or_none()
        if old is None or old.status != "active":
            raise HTTPException(status_code=404, detail="Credential not found")
        validate_replacement(old.provider, payload.secret.get_secret_value())
        new_ref = uuid.uuid4().hex
        try:
            get_secret_provider().put(new_ref, payload.secret.get_secret_value())
        except Exception:
            raise HTTPException(status_code=503, detail="Credential secret storage is unavailable") from None
        # New version becomes active only after provider validation and secret storage.
        old.status = "revoked"
        old.updated_at = datetime.now(timezone.utc)
        replacement = IntegrationCredential(
            id=uuid.uuid4().hex, tenant_id=tenant_id, provider=old.provider,
            environment=old.environment, purpose=old.purpose,
            calling_service=service, secret_ref=new_ref, version=old.version + 1,
            status="active", expires_at=payload.expires_at, created_by=principal.subject,
        )
        session.add(replacement)
        audit(session, tenant_id=tenant_id, actor=principal.subject, action="rotate",
              outcome="success", credential_id=credential_id, calling_service=service)
        session.commit()
        return _metadata(replacement)


@router.post("/{credential_id}/revoke")
def revoke_credential(credential_id: str, principal: Principal = Depends(get_current_principal)):
    tenant_id = require_tenant(principal)
    service = require_service(principal)
    with get_session() as session:
        row = session.execute(select(IntegrationCredential).where(
            IntegrationCredential.id == credential_id,
            IntegrationCredential.tenant_id == tenant_id,
            IntegrationCredential.calling_service == service,
        )).scalar_one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="Credential not found")
        row.status = "revoked"
        row.updated_at = datetime.now(timezone.utc)
        audit(session, tenant_id=tenant_id, actor=principal.subject, action="revoke",
              outcome="success", credential_id=credential_id, calling_service=service)
        session.commit()
        return _metadata(row)
