"""Authenticated session inventory and server-enforced remote revocation service."""
from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Optional


@dataclass
class SessionRecord:
    session_id: str
    principal_id: str
    token_hash: str
    device_label: str
    created_at: str
    last_activity_at: str
    expires_at: str
    revoked: bool = False
    revoked_at: Optional[str] = None
    revoked_by: Optional[str] = None


class SessionInventoryService:
    """Manages active sessions with hashed tokens, principal isolation, and server-side revocation."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, SessionRecord] = {}
        self._audit_log: list[dict[str, Any]] = []

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    def create_session(
        self,
        *,
        principal_id: str,
        raw_token: str,
        device_label: str = "Web Browser",
        ttl_hours: int = 24,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        record = SessionRecord(
            session_id=f"SES-{uuid.uuid4().hex[:12].upper()}",
            principal_id=principal_id,
            token_hash=self._hash_token(raw_token),
            device_label=device_label[:80],
            created_at=now.isoformat(),
            last_activity_at=now.isoformat(),
            expires_at=(now + timedelta(hours=ttl_hours)).isoformat(),
        )
        with self._lock:
            self._sessions[record.session_id] = record
            return self._public_view(record, current_session_id=record.session_id)

    @staticmethod
    def _public_view(record: SessionRecord, current_session_id: Optional[str] = None) -> dict[str, Any]:
        data = asdict(record)
        data.pop("token_hash", None)
        data["is_current"] = record.session_id == current_session_id
        return data

    def list_sessions(self, *, principal_id: str, current_session_id: Optional[str] = None) -> list[dict[str, Any]]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            return [
                self._public_view(s, current_session_id=current_session_id)
                for s in self._sessions.values()
                if s.principal_id == principal_id and not s.revoked and s.expires_at > now_iso
            ]

    def is_token_active(self, *, raw_token: str) -> bool:
        th = self._hash_token(raw_token)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            for s in self._sessions.values():
                if s.token_hash == th:
                    return not s.revoked and s.expires_at > now_iso
            return False

    def revoke_session(
        self,
        *,
        session_id: str,
        actor_id: str,
        actor_role: str = "user",
    ) -> dict[str, Any]:
        with self._lock:
            record = self._sessions.get(session_id)
            if not record:
                raise KeyError("Session not found")
            if record.principal_id != actor_id and actor_role not in {"admin", "security_ops"}:
                raise PermissionError("Cannot revoke another user's session")
            record.revoked = True
            record.revoked_at = datetime.now(timezone.utc).isoformat()
            record.revoked_by = actor_id
            self._audit_log.append({
                "action": "revoke_session",
                "session_id": session_id,
                "target_principal": record.principal_id,
                "actor_id": actor_id,
                "timestamp": record.revoked_at,
            })
            return self._public_view(record)

    def revoke_other_sessions(self, *, principal_id: str, current_session_id: str) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        revoked_count = 0
        with self._lock:
            for s in self._sessions.values():
                if s.principal_id == principal_id and s.session_id != current_session_id and not s.revoked:
                    s.revoked = True
                    s.revoked_at = now_iso
                    s.revoked_by = principal_id
                    revoked_count += 1
            self._audit_log.append({
                "action": "revoke_other_sessions",
                "principal_id": principal_id,
                "revoked_count": revoked_count,
                "timestamp": now_iso,
            })
            return {"revoked_count": revoked_count}


session_inventory_service = SessionInventoryService()
