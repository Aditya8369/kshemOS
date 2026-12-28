"""Notification delivery tracking with idempotency and bounded retries."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from typing import Any, Optional

DELIVERY_STATES = {
    "queued", "processing", "delivered", "failed",
    "cancelled", "permanently_undeliverable",
}
MAX_RETRY_ATTEMPTS = 3
PERMANENT_FAILURE_CODES = {
    "INVALID_RECIPIENT", "UNREGISTERED",
    "INVALID_DESTINATION", "PERMISSION_DENIED",
}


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
    failure_reason: str = ""
    retry_history: list[dict[str, Any]] = field(default_factory=list)


class NotificationDeliveryService:
    """Tracks notification delivery lifecycle and retry history."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, DeliveryRecord] = {}
        self._idem: dict[str, str] = {}
        self._preferences: dict[str, dict[str, bool]] = {}
        self._audit_log: list[dict[str, Any]] = []

    def set_channel_preference(
        self, *, recipient_id: str, channel: str, enabled: bool
    ) -> dict[str, Any]:
        if channel not in {"sms", "email", "push"}:
            raise ValueError("Unsupported notification channel")
        with self._lock:
            prefs = self._preferences.setdefault(
                recipient_id, {"sms": True, "email": True, "push": True}
            )
            prefs[channel] = bool(enabled)
            return {"recipient_id": recipient_id, "preferences": dict(prefs)}

    def record_delivery(
        self, *, tenant_id: str, event_ref: str, recipient_id: str,
        channel: str, status: str, provider_code: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if status not in DELIVERY_STATES:
            raise ValueError(f"Invalid delivery status '{status}'")
        if not all((tenant_id, recipient_id, idempotency_key)):
            raise ValueError("Tenant, recipient and idempotency key are required")

        with self._lock:
            scoped_key = f"{tenant_id}:{event_ref}:{recipient_id}:{channel}:{idempotency_key}"
            existing_id = self._idem.get(scoped_key)
            if existing_id:
                return asdict(self._records[existing_id])

            now = datetime.now(timezone.utc).isoformat()
            permanent = (
                status == "failed"
                and provider_code.upper() in PERMANENT_FAILURE_CODES
            )
            actual_status = "permanently_undeliverable" if permanent else status
            record = DeliveryRecord(
                delivery_id=f"NTF-{uuid.uuid4().hex[:10].upper()}",
                tenant_id=tenant_id,
                event_ref=event_ref,
                recipient_id=recipient_id,
                channel=channel,
                status=actual_status,
                attempt_count=1,
                provider_code=provider_code,
                idempotency_key=idempotency_key,
                created_at=now,
                updated_at=now,
                failure_reason=provider_code if status == "failed" else "",
                retry_history=[{
                    "attempt": 1,
                    "status": actual_status,
                    "provider_code": provider_code,
                    "timestamp": now,
                }],
            )
            self._records[record.delivery_id] = record
            self._idem[scoped_key] = record.delivery_id
            return asdict(record)

    def retry_delivery(
        self, *, delivery_id: str, tenant_id: str,
        actor_id: str, reason: str,
    ) -> dict[str, Any]:
        with self._lock:
            record = self._records.get(delivery_id)
            if not record or record.tenant_id != tenant_id:
                raise KeyError("Delivery record not found")
            if record.status == "permanently_undeliverable":
                raise ValueError("Permanent failures cannot be retried")
            if record.status != "failed":
                raise ValueError("Only failed deliveries can be retried")
            if record.attempt_count >= MAX_RETRY_ATTEMPTS:
                record.status = "permanently_undeliverable"
                record.updated_at = datetime.now(timezone.utc).isoformat()
                return asdict(record)

            prefs = self._preferences.get(
                record.recipient_id, {"sms": True, "email": True, "push": True}
            )
            if not prefs.get(record.channel, True):
                record.status = "cancelled"
                record.updated_at = datetime.now(timezone.utc).isoformat()
                return asdict(record)

            record.attempt_count += 1
            record.status = "queued"
            record.updated_at = datetime.now(timezone.utc).isoformat()
            record.retry_history.append({
                "attempt": record.attempt_count,
                "status": "queued",
                "reason": reason,
                "timestamp": record.updated_at,
            })
            self._audit_log.append({
                "action": "manual_retry",
                "delivery_id": delivery_id,
                "actor_id": actor_id,
                "reason": reason,
                "timestamp": record.updated_at,
            })
            return asdict(record)

    def list_for_recipient(
        self, *, tenant_id: str, recipient_id: str,
        channel: Optional[str] = None, status: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            return [
                asdict(record) for record in self._records.values()
                if record.tenant_id == tenant_id
                and record.recipient_id == recipient_id
                and (channel is None or record.channel == channel)
                and (status is None or record.status == status)
            ]

    def list_for_tenant(self, *, tenant_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                asdict(record) for record in self._records.values()
                if record.tenant_id == tenant_id
            ]


notification_delivery_service = NotificationDeliveryService()
