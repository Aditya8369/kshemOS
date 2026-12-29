from __future__ import annotations

import copy
import hashlib
import threading
import time
import uuid
from typing import Any
from urllib.parse import urlparse

_lock = threading.RLock()
_webhooks: dict[str, dict[str, Any]] = {}
_deliveries: list[dict[str, Any]] = []


def register_webhook(
    name: str,
    endpoint: str,
    events: list[str],
    secret: str,
) -> dict[str, Any]:
    name = name.strip()
    parsed = urlparse(endpoint)

    if not name or len(name) > 120:
        raise ValueError("Webhook name must contain 1 to 120 characters")
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Webhook endpoint must use HTTPS")
    if not isinstance(events, list) or not events or len(events) > 50:
        raise ValueError("Provide between 1 and 50 subscribed events")
    if not secret or len(secret) < 32:
        raise ValueError("Webhook secret must contain at least 32 characters")

    webhook_id = str(uuid.uuid4())

    record = {
        "webhook_id": webhook_id,
        "name": name,
        "endpoint": endpoint,
        "events": sorted(set(events)),
        "secret": secret,
        "secret_hash": hashlib.sha256(secret.encode()).hexdigest(),
        "active": True,
        "created_at": int(time.time() * 1000),
    }

    with _lock:
        _webhooks[webhook_id] = record

    return _public_webhook(record)


def _public_webhook(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in ("secret", "secret_hash")
    }


def list_webhooks() -> list[dict[str, Any]]:
    with _lock:
        return [
            _public_webhook(item)
            for item in _webhooks.values()
        ]


def record_delivery(
    webhook_id: str,
    event_type: str,
    http_status: int,
    error: str | None = None,
) -> dict[str, Any]:
    if not 100 <= http_status <= 599:
        raise ValueError("HTTP status must be between 100 and 599")

    with _lock:
        webhook = _webhooks.get(webhook_id)

        if webhook is None:
            raise KeyError("Webhook not found")

        if not webhook["active"]:
            raise ValueError("Webhook is disabled")

        if event_type not in webhook["events"]:
            raise ValueError("Event is not subscribed by this webhook")

        success = 200 <= http_status < 300

        delivery = {
            "delivery_id": str(uuid.uuid4()),
            "webhook_id": webhook_id,
            "event_type": event_type,
            "http_status": http_status,
            "status": "delivered" if success else "failed",
            "error": None if success else (error or "HTTP delivery failed")[:500],
            "created_at": int(time.time() * 1000),
        }

        _deliveries.append(delivery)
        return copy.deepcopy(delivery)


def list_deliveries(
    webhook_id: str | None = None,
    failed_only: bool = False,
    limit: int = 100,
) -> list[dict[str, Any]]:
    with _lock:
        items = copy.deepcopy(_deliveries)

    if webhook_id:
        items = [item for item in items if item["webhook_id"] == webhook_id]

    if failed_only:
        items = [item for item in items if item["status"] == "failed"]

    return sorted(
        items,
        key=lambda item: item["created_at"],
        reverse=True,
    )[:max(1, min(limit, 500))]


def reset() -> None:
    with _lock:
        _webhooks.clear()
        _deliveries.clear()
