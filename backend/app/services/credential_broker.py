"""Credential encryption/provider boundary and tenant-scoped broker operations."""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Callable, Protocol

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import select

from app.services.credential_broker_models import (
    CredentialAuditEvent, CredentialSecretEnvelope, IntegrationCredential,
)
from app.services.persistence import get_session
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter


class SecretProvider(Protocol):
    def put(self, secret_ref: str, value: str) -> None: ...
    def get(self, secret_ref: str) -> str: ...
    def delete(self, secret_ref: str) -> None: ...


class FernetEnvelopeProvider:
    """Local envelope provider. Its key must be injected from an external secret store."""
    def __init__(self, key: str | None = None):
        raw_key = key or os.getenv("KSHEMOS_CREDENTIAL_FERNET_KEY", "")
        if not raw_key:
            raise RuntimeError("Credential encryption key is not configured")
        try:
            self.fernet = Fernet(raw_key.encode("ascii"))
        except (ValueError, UnicodeEncodeError) as exc:
            raise RuntimeError("Credential encryption configuration is invalid") from exc

    def put(self, secret_ref: str, value: str) -> None:
        from app.services.credential_broker_models import CredentialSecretEnvelope
        with get_session() as session:
            session.add(CredentialSecretEnvelope(
                secret_ref=secret_ref,
                ciphertext=self.fernet.encrypt(value.encode("utf-8")),
            ))
            session.commit()

    def get(self, secret_ref: str) -> str:
        with get_session() as session:
            row = session.get(CredentialSecretEnvelope, secret_ref)
            if row is None:
                raise KeyError("secret_not_found")
            ciphertext = bytes(row.ciphertext)
        try:
            return self.fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as exc:
            raise RuntimeError("Credential decryption failed") from exc

    def delete(self, secret_ref: str) -> None:
        with get_session() as session:
            row = session.get(CredentialSecretEnvelope, secret_ref)
            if row is not None:
                session.delete(row)
                session.commit()


def get_secret_provider() -> SecretProvider:
    # Production deployments should replace this factory with their KMS/secret-manager
    # adapter. This local envelope provider is intentionally fail-closed without a key.
    provider = os.getenv("KSHEMOS_CREDENTIAL_SECRET_PROVIDER", "fernet")
    if os.getenv("KSHEMOS_ENVIRONMENT", "development").lower() == "production" and provider == "fernet":
        raise RuntimeError("Production requires an approved external secret-manager adapter")
    if provider != "fernet":
        raise RuntimeError("Configured credential secret provider is unavailable")
    return FernetEnvelopeProvider()


_credential_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60.0)

_VALIDATORS: dict[str, Callable[[str], bool]] = {
    "mock": lambda secret: bool(secret.strip()),
}


def register_provider_validator(provider: str, validator: Callable[[str], bool]) -> None:
    """Register an integration-specific bounded validator during application startup."""
    _VALIDATORS[provider.lower()] = validator


def validate_replacement(provider: str, secret: str) -> None:
    validator = _VALIDATORS.get(provider.lower())
    if validator is None:
        raise HTTPException(status_code=422, detail="No validator is registered for this provider")
    try:
        valid = validator(secret)
    except Exception:
        # Never expose provider exception messages; they may contain credentials.
        raise HTTPException(status_code=502, detail="Provider validation failed") from None
    if not valid:
        raise HTTPException(status_code=422, detail="Replacement credential was rejected")


def audit(session, *, tenant_id: str, actor: str, action: str, outcome: str,
          credential_id: str | None = None, calling_service: str | None = None,
          reason_code: str | None = None) -> None:
    session.add(CredentialAuditEvent(
        id=uuid.uuid4().hex, tenant_id=tenant_id, credential_id=credential_id,
        actor=actor, calling_service=calling_service, action=action,
        outcome=outcome, reason_code=reason_code,
    ))


def require_tenant(principal) -> str:
    tenant_id = getattr(principal, "tenant_id", None)
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tenant identity is required")
    return tenant_id


def require_service(principal, requested_service: str | None = None) -> str:
    service = getattr(principal, "service_id", None)
    if not isinstance(service, str) or not service.strip():
        raise HTTPException(status_code=403, detail="Calling service identity is required")
    if requested_service and requested_service != service:
        raise HTTPException(status_code=403, detail="Calling service scope mismatch")
    tenant_id = getattr(principal, "tenant_id", "")
    allowed, _, retry_after = _credential_rate_limiter.check(f"{tenant_id}:{service}")
    if not allowed:
        raise HTTPException(status_code=429, detail="Credential broker rate limit exceeded", headers={"Retry-After": str(retry_after)})
    return service
from datetime import datetime, timezone
from fastapi import HTTPException


def load_secret_for_consumer(
    *,
    secret_ref: str,
    tenant_id: str,
    calling_service: str,
    version: int,
    provider: SecretProvider | None = None,
) -> str:
    """Load an active secret version after verifying tenant and service ownership."""
    if not all((secret_ref, tenant_id, calling_service)) or version < 1:
        raise HTTPException(status_code=400, detail="Invalid secret reference")

    with get_session() as session:
        credential = session.execute(
            select(IntegrationCredential).where(
                IntegrationCredential.secret_ref == secret_ref,
                IntegrationCredential.tenant_id == tenant_id,
                IntegrationCredential.calling_service == calling_service,
                IntegrationCredential.version == version,
            )
        ).scalar_one_or_none()

        if credential is None:
            audit(
                session,
                tenant_id=tenant_id,
                actor=calling_service,
                calling_service=calling_service,
                action="secret_load",
                outcome="denied",
                reason_code="REFERENCE_NOT_FOUND",
            )
            session.commit()
            raise HTTPException(status_code=404, detail="Secret reference unavailable")

        if credential.status != "active":
            audit(
                session,
                tenant_id=tenant_id,
                credential_id=credential.id,
                actor=calling_service,
                calling_service=calling_service,
                action="secret_load",
                outcome="denied",
                reason_code="SECRET_NOT_ACTIVE",
            )
            session.commit()
            raise HTTPException(status_code=403, detail="Secret version is not active")

        if credential.expires_at is not None:
            expiry = credential.expires_at
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) >= expiry:
                audit(
                    session,
                    tenant_id=tenant_id,
                    credential_id=credential.id,
                    actor=calling_service,
                    calling_service=calling_service,
                    action="secret_load",
                    outcome="denied",
                    reason_code="SECRET_EXPIRED",
                )
                session.commit()
                raise HTTPException(status_code=403, detail="Secret version has expired")

        credential_id = credential.id

    try:
        secret = (provider or get_secret_provider()).get(secret_ref)
    except Exception:
        with get_session() as session:
            audit(
                session,
                tenant_id=tenant_id,
                credential_id=credential_id,
                actor=calling_service,
                calling_service=calling_service,
                action="secret_load",
                outcome="failed",
                reason_code="SECRET_PROVIDER_FAILURE",
            )
            session.commit()
        raise HTTPException(status_code=503, detail="Secret provider unavailable") from None

    with get_session() as session:
        audit(
            session,
            tenant_id=tenant_id,
            credential_id=credential_id,
            actor=calling_service,
            calling_service=calling_service,
            action="secret_load",
            outcome="success",
        )
        session.commit()

    return secret
