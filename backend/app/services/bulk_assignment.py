"""Bulk incident assignment with dry-run preview, idempotency, and per-incident audit events."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

SUPERVISOR_ROLES = {"supervisor", "commander", "admin"}


@dataclass
class BulkPreviewItem:
    incident_id: str
    eligible: bool
    reason: str
    current_assignee: Optional[str]


class BulkAssignmentService:
    """Handles dry-run preview and idempotent execution of bulk incident assignments."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._idempotency_cache: dict[str, dict[str, Any]] = {}
        self._audit_log: list[dict[str, Any]] = []
        # In-memory incident state for standalone verification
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
        for iid in incident_ids:
            inc = self._incidents.get(iid)
            if not inc or inc["tenant_id"] != tenant_id:
                items.append(BulkPreviewItem(iid, False, "incident_not_found", None))
            elif inc["status"] in {"closed", "locked"}:
                items.append(BulkPreviewItem(iid, False, f"status_{inc['status']}", inc["assignee"]))
            else:
                items.append(BulkPreviewItem(iid, True, "eligible", inc["assignee"]))

        return {
            "target_responder": target_responder,
            "eligible_count": sum(1 for i in items if i.eligible),
            "ineligible_count": sum(1 for i in items if not i.eligible),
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
    ) -> dict[str, Any]:
        if not idempotency_key or not idempotency_key.strip():
            raise ValueError("idempotency_key is required")
        with self._lock:
            if idempotency_key in self._idempotency_cache:
                return dict(self._idempotency_cache[idempotency_key])

            preview_res = self.preview(
                tenant_id=tenant_id,
                incident_ids=incident_ids,
                target_responder=target_responder,
                actor_role=actor_role,
            )
            bulk_op_id = f"BLK-{uuid.uuid4().hex[:10].upper()}"
            now = datetime.now(timezone.utc).isoformat()
            succeeded: list[str] = []
            failed: list[dict[str, str]] = []

            for item in preview_res["items"]:
                iid = item["incident_id"]
                if not item["eligible"]:
                    failed.append({"incident_id": iid, "reason": item["reason"]})
                    continue
                prev = self._incidents[iid]["assignee"]
                self._incidents[iid]["assignee"] = target_responder
                succeeded.append(iid)
                self._audit_log.append({
                    "bulk_operation_id": bulk_op_id,
                    "incident_id": iid,
                    "previous_assignee": prev,
                    "new_assignee": target_responder,
                    "actor_id": actor_id,
                    "timestamp": now,
                })

            result = {
                "bulk_operation_id": bulk_op_id,
                "target_responder": target_responder,
                "succeeded": succeeded,
                "failed": failed,
            }
            self._idempotency_cache[idempotency_key] = result
            return result


bulk_assignment_service = BulkAssignmentService()
