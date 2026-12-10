"""Zero-trust webhook HMAC verification, replay-window deduplication, and quarantine sandbox."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from typing import Any


class WebhookAuthError(Exception):
    """Raised when signature or timestamp validation fails (401)."""


class WebhookReplayError(Exception):
    """Raised when X-Delivery-ID was already processed within the replay window (409)."""


class WebhookQuarantineError(Exception):
    """Raised when a payload exceeds depth/size limits or violates schema (422)."""


def _measure_json_depth(obj: Any, current: int = 1) -> int:
    if isinstance(obj, dict):
        if not obj:
            return current
        return max(_measure_json_depth(v, current + 1) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return current
        return max(_measure_json_depth(v, current + 1) for v in obj)
    return current


class WebhookSecurityGateway:
    """Validates HMAC-SHA256 signatures, replay windows, delivery IDs, and payload safety."""

    def __init__(
        self,
        secret: str | None = None,
        replay_window_seconds: int = 300,
        max_bytes: int = 262_144,
        max_depth: int = 8,
    ) -> None:
        self._secret = (secret or os.getenv("KSHEMOS_WEBHOOK_SECRET", "kshemos-dev-webhook-secret")).encode("utf-8")
        self.replay_window_seconds = replay_window_seconds
        self.max_bytes = max_bytes
        self.max_depth = max_depth
        self._lock = threading.Lock()
        self._seen_deliveries: dict[str, float] = {}
        self._quarantine: list[dict[str, Any]] = []

    def compute_signature(self, timestamp: int, raw_body: bytes) -> str:
        msg = f"{timestamp}.".encode("ascii") + raw_body
        digest = hmac.new(self._secret, msg, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    def ingest(
        self,
        *,
        raw_body: bytes,
        signature_header: str,
        timestamp_header: str,
        delivery_id: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        current_ts = time.time() if now is None else now
        try:
            req_ts = int(timestamp_header)
        except (TypeError, ValueError) as exc:
            raise WebhookAuthError("Invalid X-Timestamp header") from exc

        if abs(current_ts - req_ts) > self.replay_window_seconds:
            raise WebhookAuthError("Webhook timestamp outside +/- 300s replay window")

        expected_sig = self.compute_signature(req_ts, raw_body)
        if not hmac.compare_digest(signature_header.strip(), expected_sig):
            raise WebhookAuthError("Invalid X-Signature-256")

        if not delivery_id or not delivery_id.strip():
            raise WebhookAuthError("Missing X-Delivery-ID")

        with self._lock:
            expired = [k for k, exp in self._seen_deliveries.items() if exp <= current_ts]
            for k in expired:
                del self._seen_deliveries[k]
            if delivery_id in self._seen_deliveries:
                raise WebhookReplayError(f"Duplicate X-Delivery-ID: {delivery_id}")
            self._seen_deliveries[delivery_id] = current_ts + self.replay_window_seconds

        if len(raw_body) > self.max_bytes:
            self._record_quarantine(delivery_id, "payload_too_large", len(raw_body))
            raise WebhookQuarantineError("Payload exceeds max byte limit")

        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            self._record_quarantine(delivery_id, "invalid_json", len(raw_body))
            raise WebhookQuarantineError("Malformed JSON payload") from exc

        if not isinstance(parsed, dict) or _measure_json_depth(parsed) > self.max_depth:
            self._record_quarantine(delivery_id, "excessive_nesting_or_non_object", len(raw_body))
            raise WebhookQuarantineError("Payload depth or structure rejected")

        return {"accepted": True, "delivery_id": delivery_id, "payload": parsed}

    def _record_quarantine(self, delivery_id: str, reason: str, size_bytes: int) -> None:
        with self._lock:
            self._quarantine.append(
                {
                    "delivery_id": delivery_id,
                    "reason": reason,
                    "size_bytes": size_bytes,
                }
            )

    def list_quarantined(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._quarantine)


webhook_gateway = WebhookSecurityGateway()
