"""Transactional bulk incident assignment with persistent idempotency keys & preview tokens."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import and_, create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.bulk_assignment_models import BulkAssignmentBatchRow, BulkAssignmentItemRow
from app.services.persistence import Base, get_session

SUPERVISOR_ROLES = {"supervisor", "commander", "admin"}
VALID_MODES = {"BEST_EFFORT", "ALL_OR_NOTHING"}


class PreviewStaleError(ValueError):
    """Raised when incident state drifted after preview token generation."""


@dataclass
class BulkPreviewItem:
    incident_id: str
    eligible: bool
    reason: str
    current_assignee: Optional[str]
    after_assignee: Optional[str] = None


def _compute_preview_token(target_responder: str, items: list[BulkPreviewItem]) -> str:
    canonical = {
        "target_responder": target_responder,
        "items": [
            {
                "incident_id": i.incident_id,
                "eligible": i.eligible,
                "reason": i.reason,
                "current_assignee": i.current_assignee,
            }
            for i in sorted(items, key=lambda x: x.incident_id)
        ],
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class BulkAssignmentService:
    """Durable dry-run preview, TOCTOU token guard & idempotent bulk incident assignment."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        self._audit_log: list[dict[str, Any]] = []
        self._incidents: dict[str, dict[str, Any]] = {
            "INC-101": {"tenant_id": "t1", "status": "open", "assignee": None},
            "INC-102": {"tenant_id": "t1", "status": "open", "assignee": "officer-a"},
            "INC-103": {"tenant_id": "t1", "status": "closed", "assignee": "officer-b"},
        }
        self._responders: dict[str, dict[str, Any]] = {
            "officer-a": {"tenant_id": "t1", "active": True},
            "officer-b": {"tenant_id": "t1", "active": True},
            "officer-inactive": {"tenant_id": "t1", "active": False},
        }
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [BulkAssignmentBatchRow.__table__, BulkAssignmentItemRow.__table__]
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
                    self._engine = create_engine(
                        "sqlite:///:memory:",
                        connect_args={"check_same_thread": False},
                        poolclass=StaticPool,
                        future=True,
                    )
                    self._session_factory = sessionmaker(
                        bind=self._engine,
                        autoflush=False,
                        autocommit=False,
                        expire_on_commit=False,
                    )
                    Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    def preview(
        self,
        *,
        tenant_id: str,
        incident_ids: list[str],
        target_responder: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if actor_role not in SUPERVISOR_ROLES:
            raise PermissionError("Supervisor role required for bulk assignment")
        responder = self._responders.get(target_responder)
        if not responder or responder["tenant_id"] != tenant_id or not responder["active"]:
            raise ValueError(f"Target responder '{target_responder}' is unavailable or unauthorized")

        items: list[BulkPreviewItem] = []
        validation_warnings: list[str] = []
        seen_ids: set[str] = set()
        for iid in incident_ids:
            if iid in seen_ids:
                validation_warnings.append(f"duplicate_incident_id:{iid}")
                continue
            seen_ids.add(iid)
            inc = self._incidents.get(iid)
            if not inc or inc["tenant_id"] != tenant_id:
                items.append(BulkPreviewItem(iid, False, "incident_not_found", None, None))
                validation_warnings.append(f"not_found:{iid}")
            elif inc["status"] in {"closed", "locked"}:
                items.append(BulkPreviewItem(iid, False, f"status_{inc['status']}", inc["assignee"], inc["assignee"]))
                validation_warnings.append(f"status_{inc['status']}:{iid}")
            else:
                items.append(BulkPreviewItem(iid, True, "eligible", inc["assignee"], target_responder))

        token = _compute_preview_token(target_responder, items)
        return {
            "target_responder": target_responder,
            "preview_token": token,
            "eligible_count": sum(1 for i in items if i.eligible),
            "ineligible_count": sum(1 for i in items if not i.eligible),
            "validation_warnings": validation_warnings,
            "items": [asdict(i) for i in items],
        }

    def apply(
        self,
        *,
        tenant_id: str,
        incident_ids: list[str],
        target_responder: str,
        idempotency_key: str,
        actor_id: str,
        actor_role: str,
        preview_token: Optional[str] = None,
        mode: str = "BEST_EFFORT",
    ) -> dict[str, Any]:
        if not idempotency_key or not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        normalized_mode = mode.upper().strip()
        if normalized_mode not in VALID_MODES:
            raise ValueError(f"Invalid mode '{mode}'; expected one of {sorted(VALID_MODES)}")

        with self._lock, self._open_session() as session:
            existing = session.execute(
                select(BulkAssignmentBatchRow).where(
                    and_(
                        BulkAssignmentBatchRow.tenant_id == tenant_id,
                        BulkAssignmentBatchRow.idempotency_key == idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return {
                    "bulk_operation_id": existing.bulk_operation_id,
                    "target_responder": existing.target_responder,
                    "mode": existing.mode,
                    "preview_token": existing.preview_token,
                    "succeeded": list(existing.succeeded),
                    "failed": list(existing.failed),
                }

            preview_res = self.preview(
                tenant_id=tenant_id,
                incident_ids=incident_ids,
                target_responder=target_responder,
                actor_role=actor_role,
            )
            if preview_token is not None and preview_token != preview_res["preview_token"]:
                raise PreviewStaleError("Incident state changed since preview; re-run preview")
            if normalized_mode == "ALL_OR_NOTHING" and preview_res["ineligible_count"] > 0:
                raise ValueError("ALL_OR_NOTHING batch aborted: one or more incidents are ineligible")

            bulk_op_id = f"BLK-{uuid.uuid4().hex[:10].upper()}"
            now = datetime.now(timezone.utc)
            succeeded: list[str] = []
            failed: list[dict[str, str]] = []
            applied_items: list[BulkAssignmentItemRow] = []

            # Snapshot prior in-memory state so partial/commit failures roll back atomically.
            incident_snapshot = {
                item["incident_id"]: self._incidents[item["incident_id"]]["assignee"]
                for item in preview_res["items"]
                if item["eligible"] and item["incident_id"] in self._incidents
            }
            audit_len_before = len(self._audit_log)

            try:
                for item in preview_res["items"]:
                    iid = item["incident_id"]
                    if not item["eligible"]:
                        failed.append({"incident_id": iid, "reason": item["reason"]})
                        continue
                    prev = self._incidents[iid]["assignee"]
                    self._incidents[iid]["assignee"] = target_responder
                    succeeded.append(iid)
                    applied_items.append(
                        BulkAssignmentItemRow(
                            bulk_operation_id=bulk_op_id,
                            incident_id=iid,
                            previous_assignee=prev,
                            new_assignee=target_responder,
                            actor_id=actor_id,
                            created_at=now,
                        )
                    )
                    self._audit_log.append({
                        "bulk_operation_id": bulk_op_id,
                        "incident_id": iid,
                        "previous_assignee": prev,
                        "new_assignee": target_responder,
                        "actor_id": actor_id,
                        "timestamp": now.isoformat(),
                    })

                session.add(
                    BulkAssignmentBatchRow(
                        bulk_operation_id=bulk_op_id,
                        tenant_id=tenant_id,
                        idempotency_key=idempotency_key,
                        target_responder=target_responder,
                        mode=normalized_mode,
                        preview_token=preview_res["preview_token"],
                        succeeded=succeeded,
                        failed=failed,
                        actor_id=actor_id,
                        created_at=now,
                    )
                )
                for row in applied_items:
                    session.add(row)
                session.commit()
            except Exception:
                session.rollback()
                for iid, prev_assignee in incident_snapshot.items():
                    self._incidents[iid]["assignee"] = prev_assignee
                del self._audit_log[audit_len_before:]
                raise

            return {
                "bulk_operation_id": bulk_op_id,
                "target_responder": target_responder,
                "mode": normalized_mode,
                "preview_token": preview_res["preview_token"],
                "succeeded": succeeded,
                "failed": failed,
            }

    def list_batch_items(self, bulk_operation_id: str) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(BulkAssignmentItemRow)
                .where(BulkAssignmentItemRow.bulk_operation_id == bulk_operation_id)
                .order_by(BulkAssignmentItemRow.id.asc())
            ).scalars().all()
            return [
                {
                    "incident_id": r.incident_id,
                    "previous_assignee": r.previous_assignee,
                    "new_assignee": r.new_assignee,
                    "actor_id": r.actor_id,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]


bulk_assignment_service = BulkAssignmentService()
