"""Notification delivery center with bounded retries, idempotency, and user-controlled channels."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

DELIVERY_STATES = {"queued", "processing", "delivered", "failed", "cancelled", "permanently_undeliverable"}
MAX_RETRY_ATTEMPTS = 3


@dataclass
class DeliveryRecord:
    delivery_id: str
    tenant_id: str
    event_ref: str
    recipient_id: str
    channel: str
    status: str
    attempt_count: int
    provider_code: str
    idempotency_key: str
    created_at: str
    updated_at: str


class NotificationDeliveryService:
    """Tracks notification delivery lifecycle, preferences, and bounded idempotent retries."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, DeliveryRecord] = {}
        self._idem: dict[str, str] = {}
        self._preferences: dict[str, dict[str, bool]] = {}
        self._audit_log: list[dict[str, Any]] = []

    def set_channel_preference(self, *, recipient_id: str, channel: str, enabled: bool) -> dict[str, Any]:
        with self._lock:
            prefs = self._preferences.setdefault(recipient_id, {"sms": True, "email": True, "push": True})
            prefs[channel] = bool(enabled)
            return {"recipient_id": recipient_id, "preferences": dict(prefs)}

    def record_delivery(
        self,
        *,
        tenant_id: str,
        event_ref: str,
        recipient_id: str,
        channel: str,
        status: str,
        provider_code: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if status not in DELIVERY_STATES:
            raise ValueError(f"Invalid delivery status '{status}'")
        with self._lock:
            if idempotency_key in self._idem:
                return asdict(self._records[self._idem[idempotency_key]])
            now = datetime.now(timezone.utc).isoformat()
            rec = DeliveryRecord(
                delivery_id=f"NTF-{uuid.uuid4().hex[:10].upper()}",
                tenant_id=tenant_id,
                event_ref=event_ref,
                recipient_id=recipient_id,
                channel=channel,
                status=status,
                attempt_count=1,
                provider_code=provider_code,
                idempotency_key=idempotency_key,
                created_at=now,
                updated_at=now,
            )
            self._records[rec.delivery_id] = rec
            self._idem[idempotency_key] = rec.delivery_id
            return asdict(rec)

    def retry_delivery(self, *, delivery_id: str, tenant_id: str, actor_id: str, reason: str) -> dict[str, Any]:
        with self._lock:
            rec = self._records.get(delivery_id)
            if not rec or rec.tenant_id != tenant_id:
                raise KeyError("Delivery record not found")
            if rec.status != "failed":
                raise ValueError("Only failed deliveries can be retried")
            if rec.attempt_count >= MAX_RETRY_ATTEMPTS:
                rec.status = "permanently_undeliverable"
                rec.updated_at = datetime.now(timezone.utc).isoformat()
                return asdict(rec)
            prefs = self._preferences.get(rec.recipient_id, {"sms": True, "email": True, "push": True})
            if not prefs.get(rec.channel, True):
                rec.status = "cancelled"
                rec.updated_at = datetime.now(timezone.utc).isoformat()
                return asdict(rec)
            rec.attempt_count += 1
            rec.status = "queued"
            rec.updated_at = datetime.now(timezone.utc).isoformat()
            self._audit_log.append({
                "action": "manual_retry",
                "delivery_id": delivery_id,
                "actor_id": actor_id,
                "reason": reason,
                "timestamp": rec.updated_at,
            })
            return asdict(rec)

    def list_for_recipient(
        self,
        *,
        tenant_id: str,
        recipient_id: str,
        channel: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            return [
                asdict(r)
                for r in self._records.values()
                if r.tenant_id == tenant_id
                and r.recipient_id == recipient_id
                and (channel is None or r.channel == channel)
                and (status is None or r.status == status)
            ]


notification_delivery_service = NotificationDeliveryService()
