"""Durable custom detection rules registry with content-addressed versioning & CAS rollback."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import DateTime, Integer, JSON, String, UniqueConstraint, and_, create_engine, select, update
from sqlalchemy.orm import Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session


class RuleConflictError(ValueError):
    """Raised on stale CAS version or duplicate immutable rule version."""


class CustomRuleVersionRow(Base):
    __tablename__ = "custom_detection_rule_versions"
    __table_args__ = (UniqueConstraint("rule_id", "version", name="uq_custom_rule_ver"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    pattern: Mapped[str] = mapped_column(String(512), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="high")
    meta: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    digest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CustomRulePointerRow(Base):
    __tablename__ = "custom_detection_rule_pointers"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    active_version: Mapped[int] = mapped_column(Integer, nullable=False)
    cas_epoch: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _rule_digest(rule_id: str, version: int, pattern: str, severity: str, meta: dict[str, Any]) -> str:
    raw = json.dumps(
        {"rule_id": rule_id, "version": version, "pattern": pattern, "severity": severity, "meta": meta},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class CustomDetectionRulesLedger:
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
        tables = [CustomRuleVersionRow.__table__, CustomRulePointerRow.__table__]
        if self._engine is not None and self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            if self._engine is not None:
                Base.metadata.create_all(bind=self._engine, tables=tables)
            else:
                try:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                except RuntimeError:
                    self._engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool, future=True)
                    self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
                    Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        return self._session_factory() if self._session_factory is not None else get_session()

    def publish_version(
        self,
        *,
        rule_id: str,
        pattern: str,
        severity: str = "high",
        meta: Optional[dict[str, Any]] = None,
        actor_id: str = "system",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        clean_meta = dict(meta or {})
        with self._lock, self._open_session() as session:
            latest = session.execute(
                select(CustomRuleVersionRow)
                .where(CustomRuleVersionRow.rule_id == rule_id)
                .order_by(CustomRuleVersionRow.version.desc())
                .limit(1)
            ).scalar_one_or_none()
            ver = (latest.version + 1) if latest else 1
            digest = _rule_digest(rule_id, ver, pattern, severity, clean_meta)
            session.add(
                CustomRuleVersionRow(
                    rule_id=rule_id,
                    version=ver,
                    pattern=pattern,
                    severity=severity,
                    meta=clean_meta,
                    digest_sha256=digest,
                    created_by=actor_id,
                    created_at=now,
                )
            )
            ptr = session.get(CustomRulePointerRow, rule_id)
            if ptr is None:
                session.add(CustomRulePointerRow(rule_id=rule_id, active_version=ver, cas_epoch=1, updated_at=now))
                epoch = 1
            else:
                epoch = int(ptr.cas_epoch)
            session.commit()
            return {"rule_id": rule_id, "version": ver, "digest_sha256": digest, "cas_epoch": epoch}

    def activate_version(self, *, rule_id: str, target_version: int, expected_cas_epoch: int) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            row = session.execute(
                select(CustomRuleVersionRow).where(
                    and_(CustomRuleVersionRow.rule_id == rule_id, CustomRuleVersionRow.version == target_version)
                )
            ).scalar_one_or_none()
            if row is None:
                raise KeyError(f"Unknown rule version: {rule_id}@{target_version}")
            next_epoch = expected_cas_epoch + 1
            res = session.execute(
                update(CustomRulePointerRow)
                .where(and_(CustomRulePointerRow.rule_id == rule_id, CustomRulePointerRow.cas_epoch == expected_cas_epoch))
                .values(active_version=target_version, cas_epoch=next_epoch, updated_at=now)
            )
            if (res.rowcount or 0) != 1:
                raise RuleConflictError(f"Stale CAS epoch {expected_cas_epoch}")
            session.commit()
            return {"rule_id": rule_id, "active_version": target_version, "cas_epoch": next_epoch}

    def verify_integrity(self, rule_id: str, version: int) -> bool:
        with self._lock, self._open_session() as session:
            row = session.execute(
                select(CustomRuleVersionRow).where(
                    and_(CustomRuleVersionRow.rule_id == rule_id, CustomRuleVersionRow.version == version)
                )
            ).scalar_one_or_none()
            if row is None:
                raise KeyError(f"Unknown rule version: {rule_id}@{version}")
            return _rule_digest(row.rule_id, row.version, row.pattern, row.severity, dict(row.meta)) == row.digest_sha256

    def get_active(self, rule_id: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            ptr = session.get(CustomRulePointerRow, rule_id)
            if ptr is None:
                raise KeyError(f"Unknown rule_id: {rule_id}")
            row = session.execute(
                select(CustomRuleVersionRow).where(
                    and_(CustomRuleVersionRow.rule_id == rule_id, CustomRuleVersionRow.version == ptr.active_version)
                )
            ).scalar_one()
            return {"rule_id": rule_id, "active_version": ptr.active_version, "cas_epoch": ptr.cas_epoch, "pattern": row.pattern, "digest_sha256": row.digest_sha256}


custom_detection_rules_ledger = CustomDetectionRulesLedger()
