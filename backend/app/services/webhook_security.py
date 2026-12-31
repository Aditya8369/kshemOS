"""Zero-trust webhook HMAC verification, SQLite-persisted replay deduplication, and quarantine re-ingestion."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from app.services import audit_ledger_db


class WebhookAuthError(Exception):
    """Raised when signature or timestamp validation fails (401)."""


class WebhookReplayError(Exception):
    """Raised when delivery nonce was already processed within the replay window (409)."""


class WebhookQuarantineError(Exception):
    """Raised when a payload exceeds depth/size limits or violates schema (422)."""


_DEFAULT_WEBHOOK_SECRET = "kshemos-dev-webhook-secret"


_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BEARER_SECRET_RE = re.compile(r"(?i)(bearer\s+)[a-z0-9._\-]{8,}")
_LONG_DIGIT_RUN_RE = re.compile(r"\b\d{12,18}\b")


def _redact_quarantine_preview(raw: str, max_chars: int = 512) -> str:
    """Strip control characters and mask common secret/PII patterns before quarantine storage."""
    sanitized = _CONTROL_CHARS_RE.sub("", raw or "")
    sanitized = _BEARER_SECRET_RE.sub(r"\1[REDACTED]", sanitized)
    sanitized = _LONG_DIGIT_RUN_RE.sub("[REDACTED_DIGITS]", sanitized)
    return sanitized[:max_chars]


def _measure_json_depth(obj: Any, current: int = 1, max_depth: int | None = None) -> int:
    """Iterative stack-based JSON depth measurement that avoids RecursionError on deep payloads."""
    if not isinstance(obj, (dict, list)):
        return current
    stack: list[tuple[Any, int]] = [(obj, current)]
    deepest = current
    while stack:
        node, depth = stack.pop()
        if depth > deepest:
            deepest = depth
        if max_depth is not None and deepest > max_depth:
            return deepest
        if isinstance(node, dict):
            for value in node.values():
                if isinstance(value, (dict, list)):
                    stack.append((value, depth + 1))
        elif isinstance(node, list):
            for value in node:
                if isinstance(value, (dict, list)):
                    stack.append((value, depth + 1))
    return deepest


class WebhookSecurityGateway:
    """Validates HMAC-SHA256 signatures across providers, persists replay nonces, and manages quarantine."""

    def __init__(
        self,
        secret: str | None = None,
        replay_window_seconds: int = 300,
        max_bytes: int = 262_144,
        max_depth: int = 8,
        db_path: str | Path | None = None,
        previous_secrets: list[str] | tuple[str, ...] | None = None,
    ) -> None:
        resolved_secret = secret or os.getenv("KSHEMOS_WEBHOOK_SECRET", _DEFAULT_WEBHOOK_SECRET)
        strict = (
            os.getenv("KSHEMOS_STRICT_AUTH_CONFIG", "").strip() == "1"
            or os.getenv("KSHEMOS_ENV", "").strip().lower() == "production"
        )
        allow_dev = os.getenv("KSHEMOS_ALLOW_DEV_SECRET", "").strip() == "1"
        if secret is None and strict and not allow_dev and resolved_secret == _DEFAULT_WEBHOOK_SECRET:
            raise WebhookAuthError("KSHEMOS_WEBHOOK_SECRET must be configured in strict/production mode")

        if replay_window_seconds < 1:
            raise ValueError("replay_window_seconds must be >= 1")
        if max_bytes < 1:
            raise ValueError("max_bytes must be >= 1")
        if max_depth < 1:
            raise ValueError("max_depth must be >= 1")
        self._secret = resolved_secret.encode("utf-8")

        configured_previous = os.getenv(
            "KSHEMOS_WEBHOOK_PREVIOUS_SECRETS", ""
        )
        previous = list(previous_secrets or [])
        previous.extend(
            item.strip()
            for item in configured_previous.split(",")
            if item.strip()
        )
        self._previous_secrets = tuple(
            item.encode("utf-8")
            for item in dict.fromkeys(previous)
            if item and item != resolved_secret
        )

        self.replay_window_seconds = replay_window_seconds
        self.max_bytes = max_bytes
        self.max_depth = max_depth
        self.db_path = str(db_path if db_path is not None else os.getenv("KSHEMOS_WEBHOOK_DB", ":memory:"))
        self._lock = threading.RLock()
        self._shared_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._shared_conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._shared_conn is not None:
            return self._shared_conn
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _close(self, conn: sqlite3.Connection) -> None:
        if self._shared_conn is None:
            conn.close()

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS webhook_deliveries (
                    provider TEXT NOT NULL,
                    delivery_id TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    seen_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY (provider, delivery_id)
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_webhook_deliveries_expires_at ON webhook_deliveries(expires_at);"
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS webhook_quarantine (
                    quarantine_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    delivery_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    raw_preview TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'QUARANTINED',
                    reviewed_by TEXT,
                    quarantined_at REAL NOT NULL,
                    reviewed_at REAL
                );
                """
            )
        finally:
            self._close(conn)

    def prune_expired_deliveries(self, now: float | None = None) -> int:
        """Delete expired replay-deduplication rows and return the number removed."""
        cutoff = time.time() if now is None else now
        with self._lock:
            conn = self._connect()
            try:
                cursor = conn.execute(
                    "DELETE FROM webhook_deliveries WHERE expires_at <= ?;",
                    (cutoff,),
                )
                return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
            finally:
                self._close(conn)

    def reset(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM webhook_deliveries;")
                conn.execute("DELETE FROM webhook_quarantine;")
                conn.execute("COMMIT;")
            finally:
                self._close(conn)

    def compute_signature(self, timestamp: int, raw_body: bytes) -> str:
        msg = f"{timestamp}.".encode("ascii") + raw_body
        digest = hmac.new(self._secret, msg, hashlib.sha256).hexdigest()
        return f"sha256={digest}"

    def _check_and_record_delivery(
        self,
        *,
        provider: str,
        delivery_id: str,
        payload_sha256: str,
        now: float,
    ) -> None:
        expires_at = now + self.replay_window_seconds
        with self._lock:
            for attempt in range(6):
                conn = self._connect()
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute("DELETE FROM webhook_deliveries WHERE expires_at <= ?;", (now,))
                    existing = conn.execute(
                        "SELECT 1 FROM webhook_deliveries WHERE provider = ? AND delivery_id = ? LIMIT 1;",
                        (provider, delivery_id),
                    ).fetchone()
                    if existing is not None:
                        conn.execute("COMMIT;")
                        raise WebhookReplayError(f"Duplicate delivery nonce for {provider}: {delivery_id}")
                    conn.execute(
                        """
                        INSERT INTO webhook_deliveries (provider, delivery_id, payload_sha256, seen_at, expires_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (provider, delivery_id, payload_sha256, now, expires_at),
                    )
                    conn.execute("COMMIT;")
                    return
                except sqlite3.OperationalError as exc:
                    try:
                        conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                    if "locked" in str(exc).lower() and attempt < 5:
                        time.sleep(0.01 * (attempt + 1))
                        continue
                    raise
                finally:
                    self._close(conn)

    def _validate_payload_safety(
        self,
        *,
        provider: str,
        delivery_id: str,
        raw_body: bytes,
        now: float,
    ) -> dict[str, Any]:
        if len(raw_body) > self.max_bytes:
            self._record_quarantine(provider, delivery_id, "payload_too_large", raw_body, now)
            raise WebhookQuarantineError("Payload exceeds max byte limit")

        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            self._record_quarantine(provider, delivery_id, "invalid_json", raw_body, now)
            raise WebhookQuarantineError("Malformed JSON payload") from exc

        if not isinstance(parsed, dict) or _measure_json_depth(parsed) > self.max_depth:
            self._record_quarantine(provider, delivery_id, "excessive_nesting_or_non_object", raw_body, now)
            raise WebhookQuarantineError("Payload depth or structure rejected")

        return parsed

    def ingest(
        self,
        *,
        raw_body: bytes,
        signature_header: str,
        timestamp_header: str,
        delivery_id: str,
        provider: str = "kshemos",
        now: float | None = None,
    ) -> dict[str, Any]:
        current_ts = time.time() if now is None else float(now)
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

        clean_delivery_id = delivery_id.strip()
        payload_sha = hashlib.sha256(raw_body).hexdigest()
        self._check_and_record_delivery(
            provider=provider,
            delivery_id=clean_delivery_id,
            payload_sha256=payload_sha,
            now=current_ts,
        )

        parsed = self._validate_payload_safety(
            provider=provider,
            delivery_id=clean_delivery_id,
            raw_body=raw_body,
            now=current_ts,
        )
        return {"accepted": True, "delivery_id": clean_delivery_id, "payload": parsed}

    def verify_provider_webhook(
        self,
        *,
        raw_body: bytes,
        headers: dict[str, str],
        secret_override: str | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Verify provider webhooks with HMAC, rotation, and replay protection."""
        current_ts = time.time() if now is None else float(now)
        norm = {k.lower(): v for k, v in (headers or {}).items()}

        secrets_to_check = []
        if secret_override:
            secrets_to_check.append(secret_override.encode("utf-8"))
        secrets_to_check.append(self._secret)
        secrets_to_check.extend(self._previous_secrets)

        # Remove duplicate keys without changing their priority.
        secrets_to_check = list(dict.fromkeys(secrets_to_check))

        tg_token = norm.get("x-telegram-bot-api-secret-token")
        meta_sig = norm.get("x-hub-signature-256")
        generic_sig = (
            norm.get("x-signature-256")
            or norm.get("x-signature-sha256")
            or norm.get("x-webhook-signature")
            or norm.get("x-gateway-hmac")
        )

        provider = "messaging_gateway"
        authenticated = False
        req_ts: int | None = None

        ts_header = norm.get("x-timestamp") or norm.get("x-webhook-timestamp")

        if tg_token:
            provider = "telegram"
            authenticated = any(
                hmac.compare_digest(tg_token.strip().encode("utf-8"), candidate)
                for candidate in secrets_to_check
            )

        elif meta_sig or generic_sig:
            if not ts_header or not str(ts_header).strip():
                raise WebhookAuthError("Missing webhook timestamp header")

            try:
                req_ts = int(ts_header)
            except (TypeError, ValueError) as exc:
                raise WebhookAuthError("Invalid webhook timestamp header") from exc

            if abs(current_ts - req_ts) > self.replay_window_seconds:
                raise WebhookAuthError("Webhook timestamp outside replay window")

            if meta_sig:
                provider = "whatsapp"
                provided = meta_sig.replace("sha256=", "").strip().lower()
                authenticated = any(
                    hmac.compare_digest(
                        provided,
                        hmac.new(candidate, raw_body, hashlib.sha256).hexdigest(),
                    )
                    for candidate in secrets_to_check
                )
            else:
                provided = generic_sig.replace("sha256=", "").strip().lower()

                for candidate in secrets_to_check:
                    raw_expected = hmac.new(
                        candidate, raw_body, hashlib.sha256
                    ).hexdigest()

                    timestamp_expected = hmac.new(
                        candidate,
                        f"{req_ts}.".encode("ascii") + raw_body,
                        hashlib.sha256,
                    ).hexdigest()

                    if (
                        hmac.compare_digest(provided, raw_expected)
                        or hmac.compare_digest(provided, timestamp_expected)
                    ):
                        authenticated = True
                        break

        if not authenticated:
            raise WebhookAuthError(
                "Invalid or missing webhook HMAC authentication signature."
            )

        delivery_id = (
            norm.get("x-delivery-id")
            or norm.get("x-webhook-delivery-id")
            or norm.get("x-request-id")
            or ""
        ).strip()

        parsed_for_id: dict[str, Any] | None = None

        if not delivery_id:
            try:
                tmp_obj = json.loads(raw_body.decode("utf-8"))
                if isinstance(tmp_obj, dict):
                    parsed_for_id = tmp_obj

                    if tmp_obj.get("update_id") is not None:
                        delivery_id = f"tg:{tmp_obj['update_id']}"

                    elif provider == "whatsapp":
                        entries = tmp_obj.get("entry", [])
                        if isinstance(entries, list):
                            for entry in entries:
                                if not isinstance(entry, dict):
                                    continue
                                changes = entry.get("changes", [])
                                if not isinstance(changes, list):
                                    continue
                                for change in changes:
                                    if not isinstance(change, dict):
                                        continue
                                    value = change.get("value", {})
                                    if not isinstance(value, dict):
                                        continue
                                    messages = value.get("messages", [])
                                    if isinstance(messages, list) and messages:
                                        message = messages[0]
                                        if isinstance(message, dict) and message.get("id"):
                                            delivery_id = str(message["id"])
                                            break
                                if delivery_id:
                                    break
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass

        if not delivery_id:
            raise WebhookAuthError("Missing webhook delivery identifier")

        self._check_and_record_delivery(
            provider=provider,
            delivery_id=delivery_id,
            payload_sha256=hashlib.sha256(raw_body).hexdigest(),
            now=current_ts,
        )

        parsed = self._validate_payload_safety(
            provider=provider,
            delivery_id=delivery_id,
            raw_body=raw_body,
            now=current_ts,
        )

        return {
            "accepted": True,
            "provider": provider,
            "delivery_id": delivery_id,
            "payload": parsed_for_id if parsed_for_id is not None else parsed,
        }

    def _record_quarantine(
        self,
        provider: str,
        delivery_id: str,
        reason: str,
        raw_body: bytes,
        now: float,
    ) -> str:
        qid = f"QRN-{uuid.uuid4().hex[:10].upper()}"
        preview = raw_body[:4096].decode("utf-8", errors="replace")
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    INSERT INTO webhook_quarantine (
                        quarantine_id, provider, delivery_id, reason, size_bytes, raw_preview, status, quarantined_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'QUARANTINED', ?);
                    """,
                    (qid, provider, delivery_id, reason, len(raw_body), preview, now),
                )
                conn.execute("COMMIT;")
            finally:
                self._close(conn)
        return qid

    def list_quarantined(self, status_filter: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                if status_filter:
                    rows = conn.execute(
                        """
                        SELECT quarantine_id, provider, delivery_id, reason, size_bytes, status, reviewed_by, quarantined_at, reviewed_at
                        FROM webhook_quarantine WHERE status = ? ORDER BY quarantined_at DESC;
                        """,
                        (status_filter,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT quarantine_id, provider, delivery_id, reason, size_bytes, status, reviewed_by, quarantined_at, reviewed_at
                        FROM webhook_quarantine ORDER BY quarantined_at DESC;
                        """
                    ).fetchall()
                return [
                    {
                        "quarantine_id": r[0],
                        "provider": r[1],
                        "delivery_id": r[2],
                        "reason": r[3],
                        "size_bytes": r[4],
                        "status": r[5],
                        "reviewed_by": r[6],
                        "quarantined_at": r[7],
                        "reviewed_at": r[8],
                    }
                    for r in rows
                ]
            finally:
                self._close(conn)

    def discard_quarantined(self, quarantine_id: str, actor_id: str) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                row = conn.execute(
                    "SELECT quarantine_id, delivery_id FROM webhook_quarantine WHERE quarantine_id = ?;",
                    (quarantine_id,),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT;")
                    raise KeyError(f"Unknown quarantine_id: {quarantine_id}")
                conn.execute(
                    "UPDATE webhook_quarantine SET status = 'DISCARDED', reviewed_by = ?, reviewed_at = ? WHERE quarantine_id = ?;",
                    (actor_id, now, quarantine_id),
                )
                conn.execute("COMMIT;")
            finally:
                self._close(conn)

        try:
            audit_ledger_db.persistent_audit_ledger.append_event(
                actor_id=actor_id,
                actor_role="supervisor",
                action="WEBHOOK_QUARANTINE_DISCARDED",
                resource_type="webhook_quarantine",
                outcome="success",
                metadata={"quarantine_id": quarantine_id},
            )
        except Exception:
            pass
        return {"quarantine_id": quarantine_id, "status": "DISCARDED", "reviewed_by": actor_id}

    def replay_quarantined(self, quarantine_id: str, actor_id: str) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                row = conn.execute(
                    "SELECT quarantine_id, delivery_id, raw_preview, status FROM webhook_quarantine WHERE quarantine_id = ?;",
                    (quarantine_id,),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT;")
                    raise KeyError(f"Unknown quarantine_id: {quarantine_id}")
                raw_preview = row[2]
                parsed = json.loads(raw_preview)
                conn.execute(
                    "UPDATE webhook_quarantine SET status = 'REPLAYED', reviewed_by = ?, reviewed_at = ? WHERE quarantine_id = ?;",
                    (actor_id, now, quarantine_id),
                )
                conn.execute("COMMIT;")
            except json.JSONDecodeError as exc:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise WebhookQuarantineError("Quarantined payload cannot be parsed as JSON for replay") from exc
            finally:
                self._close(conn)

        try:
            audit_ledger_db.persistent_audit_ledger.append_event(
                actor_id=actor_id,
                actor_role="supervisor",
                action="WEBHOOK_QUARANTINE_REPLAYED",
                resource_type="webhook_quarantine",
                outcome="success",
                metadata={"quarantine_id": quarantine_id},
            )
        except Exception:
            pass
        return {"quarantine_id": quarantine_id, "status": "REPLAYED", "reviewed_by": actor_id, "payload": parsed}


webhook_gateway = WebhookSecurityGateway()
