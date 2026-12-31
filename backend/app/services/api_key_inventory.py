"""DB-backed public API key inventory with dual-key rotation grace windows and fail-closed auth."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.services.api_key_inventory_models import ApiKeyAuditRow, ApiKeyRow
from app.services.persistence import Base, get_session

ALLOWED_SCOPES = {"incidents:read", "advisories:read", "takedown:submit", "telemetry:write"}
MAX_TTL_DAYS = 90
MAX_GRACE_SECONDS = 7 * 24 * 3600


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ApiKeyInventoryService:
    """Durable, tenant-scoped API key inventory with constant-time validation & rotation lineage."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [ApiKeyRow.__table__, ApiKeyAuditRow.__table__]
        if self._engine is not None:
            Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True
            return
        if not self._schema_ready:
            with self._lock:
                if not self._schema_ready:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                    self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    @staticmethod
    def _hash_secret(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @staticmethod
    def _public_view(row: ApiKeyRow) -> dict[str, Any]:
        return {
            "key_id": row.key_id,
            "tenant_id": row.tenant_id,
            "owner": row.owner,
            "purpose": row.purpose,
            "scopes": list(row.scopes),
            "key_prefix": row.key_prefix,
            "created_at": _ensure_utc(row.created_at).isoformat(),
            "expires_at": _ensure_utc(row.expires_at).isoformat(),
            "grace_expires_at": _ensure_utc(row.grace_expires_at).isoformat() if row.grace_expires_at else None,
            "rotated_from_key_id": row.rotated_from_key_id,
            "last_used_at": _ensure_utc(row.last_used_at).isoformat() if row.last_used_at else None,
            "revoked": bool(row.revoked),
            "revoked_at": _ensure_utc(row.revoked_at).isoformat() if row.revoked_at else None,
            "version": row.version,
        }

    @staticmethod
    def _record_audit(
        session,
        *,
        action: str,
        key_id: str,
        tenant_id: str,
        actor_id: str = "system",
        detail: str = "",
        timestamp: datetime | None = None,
    ) -> None:
        session.add(
            ApiKeyAuditRow(
                action=action,
                key_id=key_id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                detail=detail[:256],
                timestamp=_ensure_utc(timestamp or datetime.now(timezone.utc)),
            )
        )

    def create_key(
        self,
        *,
        tenant_id: str,
        owner: str,
        purpose: str,
        scopes: list[str],
        ttl_days: int = 30,
        actor_id: str = "system",
    ) -> dict[str, Any]:
        if not owner.strip() or not purpose.strip():
            raise ValueError("owner and purpose are required")
        if not scopes or "*" in scopes or not set(scopes).issubset(ALLOWED_SCOPES):
            raise ValueError("Invalid or wildcard scopes are not permitted")
        if not 1 <= ttl_days <= MAX_TTL_DAYS:
            raise ValueError(f"ttl_days must be between 1 and {MAX_TTL_DAYS}")

        raw_secret = f"ksh_{secrets.token_urlsafe(24)}"
        now = datetime.now(timezone.utc)
        row = ApiKeyRow(
            key_id=f"KEY-{uuid.uuid4().hex[:10].upper()}",
            tenant_id=tenant_id,
            owner=owner.strip(),
            purpose=purpose.strip(),
            scopes=sorted(set(scopes)),
            key_hash=self._hash_secret(raw_secret),
            key_prefix=raw_secret[:10],
            created_at=now,
            expires_at=now + timedelta(days=ttl_days),
            revoked=False,
            version=1,
        )
        with self._lock, self._open_session() as session:
            session.add(row)
            self._record_audit(
                session,
                action="create_key",
                key_id=row.key_id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                detail=f"owner={row.owner}",
                timestamp=now,
            )
            session.commit()
            return {"key": self._public_view(row), "secret_once": raw_secret}

    def rotate_key(
        self,
        *,
        key_id: str,
        tenant_id: str,
        actor_id: str,
        grace_seconds: int = 3600,
        ttl_days: int = 30,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        if not 0 <= grace_seconds <= MAX_GRACE_SECONDS:
            raise ValueError(f"grace_seconds must be between 0 and {MAX_GRACE_SECONDS}")
        if not 1 <= ttl_days <= MAX_TTL_DAYS:
            raise ValueError(f"ttl_days must be between 1 and {MAX_TTL_DAYS}")
        current = _ensure_utc(now or datetime.now(timezone.utc))

        with self._lock, self._open_session() as session:
            old = session.get(ApiKeyRow, key_id)
            if old is None or old.tenant_id != tenant_id:
                raise KeyError("API key not found")
            if old.revoked:
                raise PermissionError("Cannot rotate a revoked API key")

            grace_cap = min(current + timedelta(seconds=grace_seconds), _ensure_utc(old.expires_at))
            old.grace_expires_at = grace_cap
            if grace_seconds == 0:
                old.revoked = True
                old.revoked_at = current
            old.version += 1

            raw_secret = f"ksh_{secrets.token_urlsafe(24)}"
            successor = ApiKeyRow(
                key_id=f"KEY-{uuid.uuid4().hex[:10].upper()}",
                tenant_id=old.tenant_id,
                owner=old.owner,
                purpose=old.purpose,
                scopes=list(old.scopes),
                key_hash=self._hash_secret(raw_secret),
                key_prefix=raw_secret[:10],
                created_at=current,
                expires_at=current + timedelta(days=ttl_days),
                rotated_from_key_id=old.key_id,
                revoked=False,
                version=1,
            )
            session.add(successor)
            self._record_audit(
                session,
                action="rotate_key",
                key_id=old.key_id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                detail=f"successor={successor.key_id}",
                timestamp=current,
            )
            session.commit()
            return {
                "previous_key": self._public_view(old),
                "key": self._public_view(successor),
                "secret_once": raw_secret,
            }

    def validate_key(
        self,
        *,
        raw_secret: str,
        required_scope: str,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        kh = self._hash_secret(raw_secret)
        current = _ensure_utc(now or datetime.now(timezone.utc))
        with self._lock, self._open_session() as session:
            candidate = session.execute(select(ApiKeyRow).where(ApiKeyRow.key_hash == kh)).scalar_one_or_none()
            if candidate is None or not hmac.compare_digest(candidate.key_hash, kh):
                raise PermissionError("Invalid API key")
            if tenant_id is not None and candidate.tenant_id != tenant_id:
                self._record_audit(
                    session,
                    action="tenant_denied",
                    key_id=candidate.key_id,
                    tenant_id=candidate.tenant_id,
                    detail=f"requested_tenant={tenant_id}",
                    timestamp=current,
                )
                session.commit()
                raise PermissionError("API key is not authorized for this tenant")
            if candidate.revoked:
                self._record_audit(
                    session,
                    action="revoked_use",
                    key_id=candidate.key_id,
                    tenant_id=candidate.tenant_id,
                    timestamp=current,
                )
                session.commit()
                raise PermissionError("API key has been revoked")

            effective_expiry = _ensure_utc(candidate.expires_at)
            if candidate.grace_expires_at is not None:
                effective_expiry = min(effective_expiry, _ensure_utc(candidate.grace_expires_at))
            if current >= effective_expiry:
                self._record_audit(
                    session,
                    action="expired_use",
                    key_id=candidate.key_id,
                    tenant_id=candidate.tenant_id,
                    timestamp=current,
                )
                session.commit()
                raise PermissionError("API key has expired")
            if required_scope not in candidate.scopes:
                self._record_audit(
                    session,
                    action="scope_denied",
                    key_id=candidate.key_id,
                    tenant_id=candidate.tenant_id,
                    detail=f"scope={required_scope}",
                    timestamp=current,
                )
                session.commit()
                raise PermissionError(f"API key lacks required scope '{required_scope}'")

            candidate.last_used_at = current
            session.commit()
            return self._public_view(candidate)

    def revoke_key(self, *, key_id: str, tenant_id: str, actor_id: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.get(ApiKeyRow, key_id)
            if not row or row.tenant_id != tenant_id:
                raise KeyError("API key not found")
            row.revoked = True
            row.revoked_at = now
            row.version += 1
            self._record_audit(
                session,
                action="revoke_key",
                key_id=key_id,
                tenant_id=tenant_id,
                actor_id=actor_id,
                timestamp=now,
            )
            session.commit()
            return self._public_view(row)

    def revoke_lineage(self, *, key_id: str, tenant_id: str, actor_id: str) -> list[dict[str, Any]]:
        """Emergency kill-switch revoking an API key plus all ancestors and descendants in its rotation lineage."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            target = session.get(ApiKeyRow, key_id)
            if not target or target.tenant_id != tenant_id:
                raise KeyError("API key not found")
            tenant_rows = session.execute(select(ApiKeyRow).where(ApiKeyRow.tenant_id == tenant_id)).scalars().all()
            by_id = {r.key_id: r for r in tenant_rows}
            children: dict[str, list[str]] = {}
            for r in tenant_rows:
                if r.rotated_from_key_id:
                    children.setdefault(r.rotated_from_key_id, []).append(r.key_id)

            root_id = target.key_id
            while by_id.get(root_id) and by_id[root_id].rotated_from_key_id in by_id:
                root_id = by_id[root_id].rotated_from_key_id  # type: ignore[assignment]

            queue = [root_id]
            visited: set[str] = set()
            revoked_views: list[dict[str, Any]] = []
            while queue:
                curr = queue.pop(0)
                if curr in visited:
                    continue
                visited.add(curr)
                row = by_id.get(curr)
                if row is not None:
                    row.revoked = True
                    row.revoked_at = now
                    row.version += 1
                    self._record_audit(
                        session,
                        action="revoke_lineage",
                        key_id=row.key_id,
                        tenant_id=tenant_id,
                        actor_id=actor_id,
                        detail=f"root={root_id}",
                        timestamp=now,
                    )
                    revoked_views.append(self._public_view(row))
                queue.extend(children.get(curr, []))
            session.commit()
            return revoked_views

    def sweep_expired_and_unused_keys(
        self,
        *,
        tenant_id: str | None = None,
        unused_ttl_days: int = 30,
        now: datetime | None = None,
        actor_id: str = "system-sweeper",
    ) -> dict[str, Any]:
        """Revoke grace-expired, hard-expired, and stale unused API keys with audit records."""
        if unused_ttl_days < 1:
            raise ValueError("unused_ttl_days must be >= 1")
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError("tenant_id is required for tenant-scoped key sweeps")
        current = _ensure_utc(now or datetime.now(timezone.utc))
        unused_cutoff = current - timedelta(days=unused_ttl_days)

        grace_revoked: list[str] = []
        expired_revoked: list[str] = []
        unused_revoked: list[str] = []

        with self._lock, self._open_session() as session:
            stmt = select(ApiKeyRow).where(ApiKeyRow.revoked.is_(False))
            if tenant_id is not None:
                stmt = stmt.where(ApiKeyRow.tenant_id == tenant_id)
            rows = session.execute(stmt).scalars().all()

            for row in rows:
                grace_exp = _ensure_utc(row.grace_expires_at) if row.grace_expires_at else None
                hard_exp = _ensure_utc(row.expires_at)
                last_activity = _ensure_utc(row.last_used_at) if row.last_used_at else _ensure_utc(row.created_at)

                reason_action: str | None = None
                detail = ""
                if grace_exp is not None and current >= grace_exp:
                    reason_action = "sweep_grace_expired"
                    detail = f"grace_expires_at={grace_exp.isoformat()}"
                    grace_revoked.append(row.key_id)
                elif current >= hard_exp:
                    reason_action = "sweep_expired"
                    detail = f"expires_at={hard_exp.isoformat()}"
                    expired_revoked.append(row.key_id)
                elif last_activity <= unused_cutoff:
                    reason_action = "sweep_unused"
                    detail = f"unused_ttl_days={unused_ttl_days}"
                    unused_revoked.append(row.key_id)

                if reason_action is not None:
                    row.revoked = True
                    row.revoked_at = current
                    row.version += 1
                    self._record_audit(
                        session,
                        action=reason_action,
                        key_id=row.key_id,
                        tenant_id=row.tenant_id,
                        actor_id=actor_id,
                        detail=detail,
                        timestamp=current,
                    )

            session.commit()

        return {
            "swept_at": current.isoformat(),
            "unused_ttl_days": unused_ttl_days,
            "revoked_grace_expired": sorted(grace_revoked),
            "revoked_expired": sorted(expired_revoked),
            "revoked_unused": sorted(unused_revoked),
            "total_revoked": len(grace_revoked) + len(expired_revoked) + len(unused_revoked),
        }

    def list_keys(self, *, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(select(ApiKeyRow).where(ApiKeyRow.tenant_id == tenant_id)).scalars().all()
            return [self._public_view(k) for k in rows]

    def list_audit_events(self, *, tenant_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(ApiKeyAuditRow)
                .where(ApiKeyAuditRow.tenant_id == tenant_id)
                .order_by(ApiKeyAuditRow.timestamp.desc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "action": r.action,
                    "key_id": r.key_id,
                    "tenant_id": r.tenant_id,
                    "actor_id": r.actor_id,
                    "detail": r.detail,
                    "timestamp": _ensure_utc(r.timestamp).isoformat(),
                }
                for r in rows
            ]


api_key_inventory_service = ApiKeyInventoryService()
