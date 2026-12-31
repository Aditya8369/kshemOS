from __future__ import annotations

import copy
import hashlib
import hmac
import ipaddress
import threading
import time
import uuid
from typing import Any
from urllib.parse import urlparse

_lock = threading.RLock()
_webhooks: dict[str, dict[str, Any]] = {}
_deliveries: list[dict[str, Any]] = []

MAX_DELIVERIES_RETENTION = 5000
DEFAULT_MAX_ATTEMPTS = 5
_BLOCKED_HOSTS = frozenset({"localhost", "localhost.localdomain", "metadata.google.internal", "metadata"})
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan")


def _validate_webhook_endpoint(endpoint: str) -> str:
    cleaned = (endpoint or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Webhook endpoint must use HTTPS")
    if parsed.username or parsed.password:
        raise ValueError("Webhook endpoint must not contain embedded credentials")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES):
        raise ValueError("Webhook endpoint host is blocked by SSRF policy")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast):
        raise ValueError("Webhook endpoint IP is blocked by SSRF policy")
    return cleaned


def sign_webhook_payload(secret: str, timestamp: int, body_bytes: bytes) -> str:
    """Compute HMAC-SHA256 signature header value for outbound webhook payloads."""
    signed = f"{timestamp}.".encode("utf-8") + body_bytes
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _next_retry_timestamp(attempt_count: int, now_ms: int) -> int:
    backoff_seconds = min(3600, 10 * (2 ** max(0, attempt_count - 1)))
    return now_ms + (backoff_seconds * 1000)


def register_webhook(
    name: str,
    endpoint: str,
    events: list[str],
    secret: str,
) -> dict[str, Any]:
    name = name.strip()
    validated_endpoint = _validate_webhook_endpoint(endpoint)

    if not name or len(name) > 120:
        raise ValueError("Webhook name must contain 1 to 120 characters")
    if not isinstance(events, list) or not events or len(events) > 50:
        raise ValueError("Provide between 1 and 50 subscribed events")
    if not secret or len(secret) < 32:
        raise ValueError("Webhook secret must contain at least 32 characters")

    webhook_id = str(uuid.uuid4())
    secret_hash = hashlib.sha256(secret.encode()).hexdigest()

    record = {
        "webhook_id": webhook_id,
        "name": name,
        "endpoint": validated_endpoint,
        "events": sorted(set(events)),
        "secret": secret,
        "secret_hash": secret_hash,
        "secret_fingerprint": secret_hash[:12],
        "active": True,
        "created_at": int(time.time() * 1000),
    }

    with _lock:
        _webhooks[webhook_id] = record

    return _public_webhook(record)


def disable_webhook(webhook_id: str) -> dict[str, Any]:
    with _lock:
        webhook = _webhooks.get(webhook_id)
        if webhook is None:
            raise KeyError("Webhook not found")
        webhook["active"] = False
        return _public_webhook(webhook)


def enable_webhook(webhook_id: str) -> dict[str, Any]:
    with _lock:
        webhook = _webhooks.get(webhook_id)
        if webhook is None:
            raise KeyError("Webhook not found")
        webhook["active"] = True
        return _public_webhook(webhook)


def delete_webhook(webhook_id: str) -> bool:
    with _lock:
        return _webhooks.pop(webhook_id, None) is not None


def rotate_webhook_secret(webhook_id: str, new_secret: str) -> dict[str, Any]:
    if not new_secret or len(new_secret) < 32:
        raise ValueError("Webhook secret must contain at least 32 characters")
    new_hash = hashlib.sha256(new_secret.encode()).hexdigest()
    with _lock:
        webhook = _webhooks.get(webhook_id)
        if webhook is None:
            raise KeyError("Webhook not found")
        webhook["previous_secret_hash"] = webhook.get("secret_hash")
        webhook["secret"] = new_secret
        webhook["secret_hash"] = new_hash
        webhook["secret_fingerprint"] = new_hash[:12]
        webhook["secret_rotated_at"] = int(time.time() * 1000)
        return _public_webhook(webhook)


def _public_webhook(record: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.items()
        if key not in ("secret", "secret_hash", "previous_secret_hash")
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
        now_ms = int(time.time() * 1000)

        delivery = {
            "delivery_id": str(uuid.uuid4()),
            "webhook_id": webhook_id,
            "event_type": event_type,
            "http_status": http_status,
            "status": "delivered" if success else "failed",
            "attempt_count": 1,
            "max_attempts": DEFAULT_MAX_ATTEMPTS,
            "next_retry_at": None if success else _next_retry_timestamp(1, now_ms),
            "error": None if success else (error or "HTTP delivery failed")[:500],
            "created_at": now_ms,
        }

        _deliveries.append(delivery)
        if len(_deliveries) > MAX_DELIVERIES_RETENTION:
            del _deliveries[: len(_deliveries) - MAX_DELIVERIES_RETENTION]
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
