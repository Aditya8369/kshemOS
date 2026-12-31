"""Idempotent mule-account freeze-notice dispatch and nodal bank delivery state tracker."""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any

_VALID_STATES = {"queued", "acknowledged", "failed"}
_ALLOWED_TRANSITIONS = {
    "queued": {"acknowledged", "failed"},
    "failed": {"queued", "acknowledged"},
    "acknowledged": set(),
}


class FreezeDispatchTracker:
    """Thread-safe idempotent freeze-notice dispatcher with audited delivery status tracking."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._by_idempotency_key: dict[str, str] = {}
        self._notices: dict[str, dict[str, Any]] = {}

    def reset(self) -> None:
        with self._lock:
            self._by_idempotency_key.clear()
            self._notices.clear()

    def dispatch(
        self,
        *,
        idempotency_key: str,
        incident_id: str,
        bank_ifsc: str,
        account_ref: str,
        amount_inr: float,
        authorized_by: str,
    ) -> dict[str, Any]:
        key = (idempotency_key or "").strip()
        if not key:
            raise ValueError("idempotency_key is required")
        if amount_inr <= 0:
            raise ValueError("amount_inr must be > 0")
        if not (bank_ifsc or "").strip() or not (account_ref or "").strip():
            raise ValueError("bank_ifsc and account_ref are required")

        with self._lock:
            existing_id = self._by_idempotency_key.get(key)
            if existing_id is not None:
                existing = dict(self._notices[existing_id])
                existing["idempotent_replay"] = True
                return existing

            notice_id = f"FRZ-{uuid.uuid4().hex[:10].upper()}"
            now = int(time.time() * 1000)
            record: dict[str, Any] = {
                "notice_id": notice_id,
                "idempotency_key": key,
                "incident_id": incident_id,
                "bank_ifsc": bank_ifsc.strip().upper(),
                "account_ref": account_ref.strip(),
                "amount_inr": round(float(amount_inr), 2),
                "authorized_by": authorized_by,
                "status": "queued",
                "history": [{"status": "queued", "timestamp_ms": now, "note": "Notice queued for nodal bank"}],
                "created_at_ms": now,
                "updated_at_ms": now,
            }
            self._by_idempotency_key[key] = notice_id
            self._notices[notice_id] = record
            result = dict(record)
            result["idempotent_replay"] = False
            return result

    def update_status(self, notice_id: str, *, new_status: str, note: str = "") -> dict[str, Any]:
        target = (new_status or "").strip().lower()
        if target not in _VALID_STATES:
            raise ValueError(f"Invalid delivery status '{new_status}'")
        with self._lock:
            rec = self._notices.get(notice_id)
            if rec is None:
                raise KeyError(f"Freeze notice '{notice_id}' not found")
            if rec["status"] == target:
                return dict(rec)
            if target not in _ALLOWED_TRANSITIONS.get(rec["status"], set()):
                raise ValueError(f"Invalid transition from '{rec['status']}' to '{target}'")
            now = int(time.time() * 1000)
            rec["status"] = target
            rec["updated_at_ms"] = now
            rec["history"].append({"status": target, "timestamp_ms": now, "note": note[:200]})
            return dict(rec)

    def get_status(self, notice_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._notices.get(notice_id)
            if rec is None:
                raise KeyError(f"Freeze notice '{notice_id}' not found")
            return dict(rec)


freeze_dispatch_tracker = FreezeDispatchTracker()
