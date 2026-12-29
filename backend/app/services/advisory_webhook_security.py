"""HMAC-SHA256 webhook signature verification, timestamp skew check, and nonce replay protection."""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
from typing import Any

DEFAULT_MAX_SKEW_SECONDS = 300


class WebhookVerificationError(PermissionError):
    """Raised when webhook authentication or replay protection fails (fail-closed)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class AdvisoryWebhookVerifier:
    """Thread-safe signed webhook verifier with timestamp skew and nonce replay protection."""

    def __init__(self, max_skew_seconds: int = DEFAULT_MAX_SKEW_SECONDS) -> None:
        self.max_skew_seconds = max(1, int(max_skew_seconds))
        self._lock = threading.RLock()
        self._subscriber_secrets: dict[str, str] = {}
        self._seen_nonces: dict[tuple[str, str], float] = {}
        self._audit_log: list[dict[str, Any]] = []

    def register_secret(self, subscriber_id: str, secret: str) -> None:
        sid = (subscriber_id or "").strip()
        if not sid or not secret:
            raise ValueError("subscriber_id and secret are required")
        with self._lock:
            self._subscriber_secrets[sid] = secret

    def reset(self) -> None:
        with self._lock:
            self._subscriber_secrets.clear()
            self._seen_nonces.clear()
            self._audit_log.clear()

    def _record_event(self, *, subscriber_id: str, outcome: str, reason: str, now_ts: float) -> None:
        self._audit_log.append(
            {
                "timestamp": int(now_ts),
                "subscriber_id": subscriber_id,
                "outcome": outcome,
                "reason": reason,
            }
        )

    def _prune_expired_nonces(self, now_ts: float) -> None:
        cutoff = now_ts - self.max_skew_seconds
        expired = [key for key, seen_at in self._seen_nonces.items() if seen_at < cutoff]
        for key in expired:
            del self._seen_nonces[key]

    @staticmethod
    def compute_signature(secret: str, timestamp: str | int, nonce: str, raw_body: bytes) -> str:
        prefix = f"{timestamp}.{nonce}.".encode("utf-8")
        return hmac.new(secret.encode("utf-8"), prefix + raw_body, hashlib.sha256).hexdigest()

    def verify_delivery(
        self,
        *,
        subscriber_id: str,
        raw_body: bytes,
        signature: str | None,
        timestamp: str | None,
        nonce: str | None,
        secret_override: str | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        """Verify HMAC-SHA256 signature, timestamp window, and nonce uniqueness atomically."""
        current_ts = time.time() if now_ts is None else float(now_ts)
        sid = (subscriber_id or "").strip()

        with self._lock:
            self._prune_expired_nonces(current_ts)

            if not sid or not signature or not timestamp or not nonce:
                self._record_event(
                    subscriber_id=sid or "unknown",
                    outcome="rejected",
                    reason="missing_headers",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError("missing_headers", "Missing required webhook security headers")

            secret = secret_override if secret_override is not None else self._subscriber_secrets.get(sid)
            if not secret:
                self._record_event(
                    subscriber_id=sid,
                    outcome="rejected",
                    reason="unknown_subscriber",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError("unknown_subscriber", "Subscriber signing secret is not provisioned")

            try:
                ts_val = int(str(timestamp).strip())
            except ValueError as exc:
                self._record_event(
                    subscriber_id=sid,
                    outcome="rejected",
                    reason="invalid_timestamp",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError("invalid_timestamp", "Invalid X-KshemOS-Timestamp header") from exc

            if abs(current_ts - ts_val) > self.max_skew_seconds:
                self._record_event(
                    subscriber_id=sid,
                    outcome="rejected",
                    reason="timestamp_out_of_window",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError(
                    "timestamp_out_of_window",
                    f"Webhook timestamp exceeds allowed skew of +/-{self.max_skew_seconds}s",
                )

            provided_sig = str(signature).strip()
            if provided_sig.lower().startswith("sha256="):
                provided_sig = provided_sig[7:]
            expected_sig = self.compute_signature(secret, ts_val, nonce.strip(), raw_body)
            if not hmac.compare_digest(provided_sig.lower(), expected_sig.lower()):
                self._record_event(
                    subscriber_id=sid,
                    outcome="rejected",
                    reason="invalid_signature",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError("invalid_signature", "Invalid X-KshemOS-Signature")

            nonce_key = (sid, nonce.strip())
            if nonce_key in self._seen_nonces:
                self._record_event(
                    subscriber_id=sid,
                    outcome="rejected",
                    reason="nonce_replay",
                    now_ts=current_ts,
                )
                raise WebhookVerificationError("nonce_replay", "Webhook nonce has already been used")

            self._seen_nonces[nonce_key] = current_ts
            self._record_event(
                subscriber_id=sid,
                outcome="accepted",
                reason="verified",
                now_ts=current_ts,
            )
            return {
                "verified": True,
                "subscriber_id": sid,
                "timestamp": ts_val,
                "nonce": nonce.strip(),
            }

    def get_audit_log(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._audit_log]


advisory_webhook_verifier = AdvisoryWebhookVerifier()
