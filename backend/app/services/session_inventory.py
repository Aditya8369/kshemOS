"""Persistent session inventory, refresh-token reuse detection & cross-worker revocation epochs."""
from __future__ import annotations

import hashlib
import secrets
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import and_, create_engine, select, update
from sqlalchemy.orm import sessionmaker

from app.services.persistence import Base, get_session
from app.services.session_inventory_models import (
    AuthSessionRow,
    PrincipalEpochRow,
    RefreshTokenRow,
    SessionAuditRow,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class RefreshTokenReuseError(PermissionError):
    """Raised when a previously consumed refresh token is replayed, triggering family revocation."""


class SessionInventoryService:
    """Durable session inventory with hashed tokens, refresh family rotation, and revocation epochs."""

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
        tables = [
            AuthSessionRow.__table__,
            RefreshTokenRow.__table__,
            PrincipalEpochRow.__table__,
            SessionAuditRow.__table__,
        ]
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
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @staticmethod
    def _current_epoch(session, principal_id: str) -> int:
        row = session.get(PrincipalEpochRow, principal_id)
        return int(row.revocation_epoch) if row is not None else 0

    @staticmethod
    def _public_view(row: AuthSessionRow, current_session_id: Optional[str] = None) -> dict[str, Any]:
        return {
            "session_id": row.session_id,
            "principal_id": row.principal_id,
            "token_family_id": row.token_family_id,
            "revocation_epoch": row.revocation_epoch,
            "device_label": row.device_label,
            "created_at": _ensure_utc(row.created_at).isoformat(),
            "last_activity_at": _ensure_utc(row.last_activity_at).isoformat(),
            "expires_at": _ensure_utc(row.expires_at).isoformat(),
            "revoked": bool(row.revoked),
            "revoked_at": _ensure_utc(row.revoked_at).isoformat() if row.revoked_at else None,
            "revoked_by": row.revoked_by,
            "is_current": row.session_id == current_session_id,
        }

    @staticmethod
    def _audit(
        session,
        *,
        action: str,
        principal_id: str,
        actor_id: str = "system",
        session_id: Optional[str] = None,
        severity: str = "INFO",
        detail: str = "",
        timestamp: datetime | None = None,
    ) -> None:
        session.add(
            SessionAuditRow(
                action=action,
                session_id=session_id,
                principal_id=principal_id,
                actor_id=actor_id,
                severity=severity,
                detail=detail[:256],
                timestamp=_ensure_utc(timestamp or datetime.now(timezone.utc)),
            )
        )

    def create_session(
        self,
        *,
        principal_id: str,
        raw_token: str,
        device_label: str = "Web Browser",
        ttl_hours: int = 24,
        raw_refresh_token: str | None = None,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        family_id = f"FAM-{uuid.uuid4().hex[:12].upper()}"
        session_id = f"SES-{uuid.uuid4().hex[:12].upper()}"
        with self._lock, self._open_session() as session:
            epoch = self._current_epoch(session, principal_id)
            row = AuthSessionRow(
                session_id=session_id,
                principal_id=principal_id,
                token_hash=self._hash_token(raw_token),
                token_family_id=family_id,
                revocation_epoch=epoch,
                device_label=device_label[:80],
                created_at=now,
                last_activity_at=now,
                expires_at=now + timedelta(hours=ttl_hours),
                revoked=False,
            )
            session.add(row)
            if raw_refresh_token:
                session.add(
                    RefreshTokenRow(
                        token_hash=self._hash_token(raw_refresh_token),
                        token_family_id=family_id,
                        session_id=session_id,
                        principal_id=principal_id,
                        status="ACTIVE",
                        created_at=now,
                        version=1,
                    )
                )
            session.commit()
            return self._public_view(row, current_session_id=session_id)

    def issue_refresh_token(self, *, session_id: str, raw_refresh_token: str | None = None) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        secret_tok = raw_refresh_token or f"rt_{secrets.token_urlsafe(24)}"
        with self._lock, self._open_session() as session:
            row = session.get(AuthSessionRow, session_id)
            if row is None:
                raise KeyError("Session not found")
            if row.revoked or row.revocation_epoch < self._current_epoch(session, row.principal_id):
                raise PermissionError("Session is revoked")
            session.add(
                RefreshTokenRow(
                    token_hash=self._hash_token(secret_tok),
                    token_family_id=row.token_family_id,
                    session_id=row.session_id,
                    principal_id=row.principal_id,
                    status="ACTIVE",
                    created_at=now,
                    version=1,
                )
            )
            session.commit()
            return {"session_id": row.session_id, "token_family_id": row.token_family_id, "refresh_token": secret_tok}

    def rotate_refresh_token(
        self,
        *,
        raw_refresh_token: str,
        new_raw_refresh_token: str | None = None,
        new_raw_access_token: str | None = None,
    ) -> dict[str, Any]:
        """Single-use refresh rotation; replay of a consumed token cascades revocation to the whole family."""
        now = datetime.now(timezone.utc)
        tok_hash = self._hash_token(raw_refresh_token)
        with self._lock, self._open_session() as session:
            rt = session.get(RefreshTokenRow, tok_hash)
            if rt is None:
                raise PermissionError("Invalid refresh token")

            if rt.status == "CONSUMED":
                # Replay attack detected: atomically revoke the entire family!
                session.execute(
                    update(RefreshTokenRow)
                    .where(RefreshTokenRow.token_family_id == rt.token_family_id)
                    .values(status="REVOKED")
                )
                session.execute(
                    update(AuthSessionRow)
                    .where(AuthSessionRow.token_family_id == rt.token_family_id)
                    .values(revoked=True, revoked_at=now, revoked_by="reuse-detector")
                )
                self._audit(
                    session,
                    action="REFRESH_TOKEN_REUSE_DETECTED",
                    session_id=rt.session_id,
                    principal_id=rt.principal_id,
                    actor_id="reuse-detector",
                    severity="CRITICAL",
                    detail=f"family={rt.token_family_id}",
                    timestamp=now,
                )
                session.commit()
                raise RefreshTokenReuseError("Refresh token reuse detected; token family revoked")

            if rt.status != "ACTIVE":
                raise PermissionError("Refresh token is revoked")

            sess = session.get(AuthSessionRow, rt.session_id)
            if sess is None or sess.revoked or sess.revocation_epoch < self._current_epoch(session, rt.principal_id):
                raise PermissionError("Session is no longer active")

            # CAS transition ACTIVE -> CONSUMED so concurrent rotation races allow exactly one winner.
            res = session.execute(
                update(RefreshTokenRow)
                .where(
                    and_(
                        RefreshTokenRow.token_hash == tok_hash,
                        RefreshTokenRow.status == "ACTIVE",
                        RefreshTokenRow.version == rt.version,
                    )
                )
                .values(status="CONSUMED", consumed_at=now, version=rt.version + 1)
            )
            if (res.rowcount or 0) != 1:
                session.commit()
                raise PermissionError("Refresh token rotation conflict")

            next_refresh = new_raw_refresh_token or f"rt_{secrets.token_urlsafe(24)}"
            session.add(
                RefreshTokenRow(
                    token_hash=self._hash_token(next_refresh),
                    token_family_id=rt.token_family_id,
                    session_id=rt.session_id,
                    principal_id=rt.principal_id,
                    status="ACTIVE",
                    created_at=now,
                    version=1,
                )
            )
            if new_raw_access_token:
                sess.token_hash = self._hash_token(new_raw_access_token)
            sess.last_activity_at = now
            self._audit(
                session,
                action="rotate_refresh_token",
                session_id=sess.session_id,
                principal_id=sess.principal_id,
                actor_id=sess.principal_id,
                detail=f"family={rt.token_family_id}",
                timestamp=now,
            )
            session.commit()
            return {
                "session_id": sess.session_id,
                "token_family_id": rt.token_family_id,
                "refresh_token": next_refresh,
            }

    def list_sessions(self, *, principal_id: str, current_session_id: Optional[str] = None) -> list[dict[str, Any]]:
        """List active sessions with concurrent-session anomaly indicators."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            epoch = self._current_epoch(session, principal_id)
            rows = session.execute(
                select(AuthSessionRow).where(
                    and_(
                        AuthSessionRow.principal_id == principal_id,
                        AuthSessionRow.revoked.is_(False),
                        AuthSessionRow.revocation_epoch >= epoch,
                    )
                )
            ).scalars().all()

            active_rows = [
                row for row in rows
                if _ensure_utc(row.expires_at) > now
            ]
            concurrent_count = len(active_rows)

            if concurrent_count >= 5:
                risk_level = "HIGH"
                risk_reason = "Unusually high number of concurrent sessions"
            elif concurrent_count >= 3:
                risk_level = "MEDIUM"
                risk_reason = "Multiple concurrent sessions detected"
            else:
                risk_level = "LOW"
                risk_reason = None

            results = []
            for row in active_rows:
                item = self._public_view(
                    row,
                    current_session_id=current_session_id,
                )
                item["risk_level"] = risk_level
                item["risk_reason"] = risk_reason
                item["concurrent_session_count"] = concurrent_count
                results.append(item)

            return results

    def is_token_active(self, *, raw_token: str) -> bool:
        th = self._hash_token(raw_token)
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            s = session.execute(select(AuthSessionRow).where(AuthSessionRow.token_hash == th)).scalar_one_or_none()
            if s is None or s.revoked:
                return False
            if _ensure_utc(s.expires_at) <= now:
                return False
            return s.revocation_epoch >= self._current_epoch(session, s.principal_id)

    def revoke_session(
        self,
        *,
        session_id: str,
        actor_id: str,
        actor_role: str = "user",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            record = session.get(AuthSessionRow, session_id)
            if not record:
                raise KeyError("Session not found")
            if record.principal_id != actor_id and actor_role not in {"admin", "security_ops"}:
                raise PermissionError("Cannot revoke another user's session")
            record.revoked = True
            record.revoked_at = now
            record.revoked_by = actor_id
            session.execute(
                update(RefreshTokenRow)
                .where(RefreshTokenRow.token_family_id == record.token_family_id)
                .values(status="REVOKED")
            )
            self._audit(
                session,
                action="revoke_session",
                session_id=session_id,
                principal_id=record.principal_id,
                actor_id=actor_id,
                timestamp=now,
            )
            session.commit()
            return self._public_view(record)

    def revoke_other_sessions(self, *, principal_id: str, current_session_id: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(AuthSessionRow).where(
                    and_(
                        AuthSessionRow.principal_id == principal_id,
                        AuthSessionRow.session_id != current_session_id,
                        AuthSessionRow.revoked.is_(False),
                    )
                )
            ).scalars().all()
            for s in rows:
                s.revoked = True
                s.revoked_at = now
                s.revoked_by = principal_id
                session.execute(
                    update(RefreshTokenRow)
                    .where(RefreshTokenRow.token_family_id == s.token_family_id)
                    .values(status="REVOKED")
                )
            self._audit(
                session,
                action="revoke_other_sessions",
                principal_id=principal_id,
                actor_id=principal_id,
                detail=f"revoked_count={len(rows)}",
                timestamp=now,
            )
            session.commit()
            return {"revoked_count": len(rows)}

    def revoke_all_principal_sessions(self, *, principal_id: str, actor_id: str) -> dict[str, Any]:
        """Atomically increment revocation epoch and revoke every active session for the principal."""
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            epoch_row = session.get(PrincipalEpochRow, principal_id)
            if epoch_row is None:
                epoch_row = PrincipalEpochRow(principal_id=principal_id, revocation_epoch=1, updated_at=now)
                session.add(epoch_row)
            else:
                epoch_row.revocation_epoch += 1
                epoch_row.updated_at = now

            res = session.execute(
                update(AuthSessionRow)
                .where(and_(AuthSessionRow.principal_id == principal_id, AuthSessionRow.revoked.is_(False)))
                .values(revoked=True, revoked_at=now, revoked_by=actor_id)
            )
            session.execute(
                update(RefreshTokenRow)
                .where(RefreshTokenRow.principal_id == principal_id)
                .values(status="REVOKED")
            )
            self._audit(
                session,
                action="revoke_all_principal_sessions",
                principal_id=principal_id,
                actor_id=actor_id,
                severity="WARNING",
                detail=f"new_epoch={epoch_row.revocation_epoch}",
                timestamp=now,
            )
            session.commit()
            return {"principal_id": principal_id, "revocation_epoch": epoch_row.revocation_epoch, "revoked_count": res.rowcount or 0}

    def list_audit_events(self, *, principal_id: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(SessionAuditRow)
                .where(SessionAuditRow.principal_id == principal_id)
                .order_by(SessionAuditRow.timestamp.desc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "action": r.action,
                    "session_id": r.session_id,
                    "principal_id": r.principal_id,
                    "actor_id": r.actor_id,
                    "severity": r.severity,
                    "detail": r.detail,
                    "timestamp": _ensure_utc(r.timestamp).isoformat(),
                }
                for r in rows
            ]


session_inventory_service = SessionInventoryService()
