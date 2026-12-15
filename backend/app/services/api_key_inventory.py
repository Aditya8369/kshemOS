"""Public API key inventory, scope validation, rotation, and expiry enforcement service."""
from __future__ import annotations

import hashlib
import secrets
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

ALLOWED_SCOPES = {"incidents:read", "advisories:read", "takedown:submit", "telemetry:write"}
MAX_TTL_DAYS = 90


@dataclass
class ApiKeyRecord:
    key_id: str
    tenant_id: str
    owner: str
    purpose: str
    scopes: list[str]
    key_hash: str
    key_prefix: str
    created_at: str
    expires_at: str
    last_used_at: Optional[str] = None
    revoked: bool = False
    revoked_at: Optional[str] = None


class ApiKeyInventoryService:
    """Manages scoped, expiring integration API keys without storing or returning raw secrets."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._keys: dict[str, ApiKeyRecord] = {}
        self._audit_log: list[dict[str, Any]] = []

    @staticmethod
    def _hash_secret(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @staticmethod
    def _public_view(rec: ApiKeyRecord) -> dict[str, Any]:
        data = asdict(rec)
        data.pop("key_hash", None)
        return data

    def create_key(
        self,
        *,
        tenant_id: str,
        owner: str,
        purpose: str,
        scopes: list[str],
        ttl_days: int = 30,
    ) -> dict[str, Any]:
        if not owner.strip() or not purpose.strip():
            raise ValueError("owner and purpose are required")
        if not scopes or "*" in scopes or not set(scopes).issubset(ALLOWED_SCOPES):
            raise ValueError("Invalid or wildcard scopes are not permitted")
        if not 1 <= ttl_days <= MAX_TTL_DAYS:
            raise ValueError(f"ttl_days must be between 1 and {MAX_TTL_DAYS}")

        raw_secret = f"ksh_{secrets.token_urlsafe(24)}"
        now = datetime.now(timezone.utc)
        rec = ApiKeyRecord(
            key_id=f"KEY-{uuid.uuid4().hex[:10].upper()}",
            tenant_id=tenant_id,
            owner=owner.strip(),
            purpose=purpose.strip(),
            scopes=sorted(set(scopes)),
            key_hash=self._hash_secret(raw_secret),
            key_prefix=raw_secret[:10],
            created_at=now.isoformat(),
            expires_at=(now + timedelta(days=ttl_days)).isoformat(),
        )
        with self._lock:
            self._keys[rec.key_id] = rec
            self._audit_log.append({"action": "create_key", "key_id": rec.key_id, "owner": owner, "timestamp": rec.created_at})
            return {"key": self._public_view(rec), "secret_once": raw_secret}

    def validate_key(self, *, raw_secret: str, required_scope: str) -> dict[str, Any]:
        kh = self._hash_secret(raw_secret)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for rec in self._keys.values():
                if rec.key_hash == kh:
                    if rec.revoked:
                        raise PermissionError("API key has been revoked")
                    if rec.expires_at <= now_iso:
                        raise PermissionError("API key has expired")
                    if required_scope not in rec.scopes:
                        raise PermissionError(f"API key lacks required scope '{required_scope}'")
                    rec.last_used_at = now_iso
                    return self._public_view(rec)
            raise PermissionError("Invalid API key")

    def revoke_key(self, *, key_id: str, tenant_id: str, actor_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._keys.get(key_id)
            if not rec or rec.tenant_id != tenant_id:
                raise KeyError("API key not found")
            rec.revoked = True
            rec.revoked_at = datetime.now(timezone.utc).isoformat()
            self._audit_log.append({"action": "revoke_key", "key_id": key_id, "actor_id": actor_id, "timestamp": rec.revoked_at})
            return self._public_view(rec)

    def list_keys(self, *, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [self._public_view(k) for k in self._keys.values() if k.tenant_id == tenant_id]


api_key_inventory_service = ApiKeyInventoryService()
