"""Transactional SQLite-backed audit ledger with monotonic hash-chain serialization."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64
SENSITIVE_KEY_MARKERS = (
    "password", "passwd", "secret", "token", "api_key",
    "private_key", "authorization", "cookie", "otp", "pin",
    "cvv", "card_number", "bank_account", "account_number",
    "aadhaar", "pan", "phone", "email", "transcript",
    "raw_payload", "reporter_name", "address",
)


def sanitize_metadata(value: Any, key: str = "", depth: int = 0) -> Any:
    """Recursively redact sensitive keys before hashing or persisting."""
    normalized = key.lower().replace("-", "_")
    if any(marker in normalized for marker in SENSITIVE_KEY_MARKERS):
        return "[REDACTED]"
    if depth > 6:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        return {
            str(k)[:80]: sanitize_metadata(v, key=str(k)[:80], depth=depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [sanitize_metadata(item, key=key, depth=depth + 1) for item in value[:50]]
    return value


def _compute_event_hash(
    sequence_id: int,
    event_id: str,
    timestamp: str,
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    outcome: str,
    metadata_json: str,
    prev_hash: str,
) -> str:
    canonical = json.dumps(
        {
            "sequence_id": sequence_id,
            "event_id": event_id,
            "timestamp": timestamp,
            "actor_id": actor_id,
            "actor_role": actor_role,
            "action": action,
            "resource_type": resource_type,
            "outcome": outcome,
            "metadata": json.loads(metadata_json),
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class PersistentAuditLedger:
    """Multi-worker safe, WAL-backed append-only audit ledger with UNIQUE(prev_hash)."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        checkpoint_interval: int = 100,
        hmac_secret: str | None = None,
    ) -> None:
        self.db_path = str(db_path or os.getenv("KSHEMOS_AUDIT_DB", ":memory:"))
        self.checkpoint_interval = max(1, checkpoint_interval)
        self._hmac_key = (hmac_secret or os.getenv("KSHEMOS_AUDIT_HMAC_KEY", "kshemos-dev-audit-key")).encode("utf-8")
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

    def _close_if_transient(self, conn: sqlite3.Connection) -> None:
        if self._shared_conn is None:
            conn.close()

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    sequence_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    timestamp TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL UNIQUE,
                    event_hash TEXT NOT NULL UNIQUE
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_checkpoints (
                    checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    up_to_sequence_id INTEGER NOT NULL UNIQUE,
                    head_hash TEXT NOT NULL,
                    hmac_signature TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
        finally:
            self._close_if_transient(conn)

    def append_event(
        self,
        *,
        actor_id: str,
        actor_role: str,
        action: str,
        resource_type: str,
        outcome: str = "success",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append an event using serialized IMMEDIATE transactions with bounded retry."""
        sanitized = sanitize_metadata(metadata or {})
        metadata_json = json.dumps(sanitized, sort_keys=True, separators=(",", ":"))
        event_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()

        for attempt in range(8):
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                row = conn.execute(
                    "SELECT sequence_id, event_hash FROM audit_events ORDER BY sequence_id DESC LIMIT 1;"
                ).fetchone()
                next_seq = 1 if row is None else int(row[0]) + 1
                prev_hash = GENESIS_HASH if row is None else str(row[1])
                event_hash = _compute_event_hash(
                    next_seq,
                    event_id,
                    ts,
                    actor_id,
                    actor_role,
                    action,
                    resource_type,
                    outcome,
                    metadata_json,
                    prev_hash,
                )
                conn.execute(
                    """
                    INSERT INTO audit_events (
                        sequence_id, event_id, timestamp, actor_id, actor_role,
                        action, resource_type, outcome, metadata_json, prev_hash, event_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        next_seq,
                        event_id,
                        ts,
                        actor_id,
                        actor_role,
                        action,
                        resource_type,
                        outcome,
                        metadata_json,
                        prev_hash,
                        event_hash,
                    ),
                )
                if next_seq % self.checkpoint_interval == 0:
                    sig = hmac.new(
                        self._hmac_key,
                        f"{next_seq}:{event_hash}".encode("utf-8"),
                        hashlib.sha256,
                    ).hexdigest()
                    conn.execute(
                        """
                        INSERT INTO audit_checkpoints (up_to_sequence_id, head_hash, hmac_signature, created_at)
                        VALUES (?, ?, ?, ?);
                        """,
                        (next_seq, event_hash, sig, ts),
                    )
                conn.execute("COMMIT;")
                return {
                    "sequence_id": next_seq,
                    "event_id": event_id,
                    "timestamp": ts,
                    "actor_id": actor_id,
                    "actor_role": actor_role,
                    "action": action,
                    "resource_type": resource_type,
                    "outcome": outcome,
                    "metadata": sanitized,
                    "prev_hash": prev_hash,
                    "event_hash": event_hash,
                }
            except sqlite3.OperationalError as exc:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                if "locked" in str(exc).lower() and attempt < 7:
                    time.sleep(0.01 * (attempt + 1))
                    continue
                raise
            finally:
                self._close_if_transient(conn)

        raise RuntimeError("Failed to append audit event after retries")

    def verify_chain(self, from_sequence_id: int = 1) -> dict[str, Any]:
        """Verify monotonic sequence_id, prev_hash linkage, and SHA-256 integrity."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT sequence_id, event_id, timestamp, actor_id, actor_role,
                       action, resource_type, outcome, metadata_json, prev_hash, event_hash
                FROM audit_events
                WHERE sequence_id >= ?
                ORDER BY sequence_id ASC;
                """,
                (from_sequence_id,),
            ).fetchall()

            if not rows:
                return {"valid": True, "checked_count": 0, "head_hash": GENESIS_HASH}

            expected_prev = GENESIS_HASH
            if from_sequence_id > 1:
                prev_row = conn.execute(
                    "SELECT event_hash FROM audit_events WHERE sequence_id = ?;",
                    (from_sequence_id - 1,),
                ).fetchone()
                if prev_row is None:
                    return {"valid": False, "failed_at": from_sequence_id, "reason": "missing_predecessor"}
                expected_prev = str(prev_row[0])

            expected_seq = from_sequence_id
            for row in rows:
                seq, eid, ts, aid, role, action, rtype, outcome, mjson, phash, ehash = row
                if seq != expected_seq or phash != expected_prev:
                    return {"valid": False, "failed_at": seq, "reason": "chain_link_mismatch"}
                recomputed = _compute_event_hash(seq, eid, ts, aid, role, action, rtype, outcome, mjson, phash)
                if recomputed != ehash:
                    return {"valid": False, "failed_at": seq, "reason": "hash_mismatch"}
                expected_prev = ehash
                expected_seq += 1

            return {
                "valid": True,
                "checked_count": len(rows),
                "head_sequence_id": expected_seq - 1,
                "head_hash": expected_prev,
            }
        finally:
            self._close_if_transient(conn)

    def verify_integrity_report(self) -> dict[str, Any]:
        """Produce a read-only integrity report covering events and signed checkpoints."""
        checked_at = datetime.now(timezone.utc).isoformat()
        issues: list[dict[str, Any]] = []
        chain = self.verify_chain()

        if not chain["valid"]:
            failed_at = chain.get("failed_at", 1)
            issues.append({
                "type": chain.get("reason", "chain_integrity_failure"),
                "from_sequence_id": failed_at,
                "to_sequence_id": failed_at,
                "details": chain,
            })

        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT sequence_id, event_hash FROM audit_events ORDER BY sequence_id"
            ).fetchall()

            sequence_row = conn.execute(
                "SELECT seq FROM sqlite_sequence WHERE name = 'audit_events'"
            ).fetchone()
            recorded_high_watermark = int(sequence_row[0]) if sequence_row else 0
            actual_head = int(rows[-1][0]) if rows else 0

            if actual_head < recorded_high_watermark:
                issues.append({
                    "type": "missing_trailing_records",
                    "from_sequence_id": actual_head + 1,
                    "to_sequence_id": recorded_high_watermark,
                    "details": "Stored sequence watermark exceeds the available event history.",
                })

            checkpoints = conn.execute(
                """SELECT checkpoint_id, up_to_sequence_id, head_hash,
                          hmac_signature FROM audit_checkpoints
                   ORDER BY up_to_sequence_id"""
            ).fetchall()

            event_hashes = {int(seq): str(digest) for seq, digest in rows}

            for checkpoint_id, sequence_id, head_hash, signature in checkpoints:
                expected_hash = event_hashes.get(int(sequence_id))
                expected_signature = hmac.new(
                    self._hmac_key,
                    f"{sequence_id}:{head_hash}".encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()

                if expected_hash is None:
                    reason = "checkpoint_event_missing"
                elif not hmac.compare_digest(str(head_hash), expected_hash):
                    reason = "checkpoint_head_mismatch"
                elif not hmac.compare_digest(str(signature), expected_signature):
                    reason = "checkpoint_signature_mismatch"
                else:
                    continue

                issues.append({
                    "type": reason,
                    "from_sequence_id": int(sequence_id),
                    "to_sequence_id": int(sequence_id),
                    "checkpoint_id": int(checkpoint_id),
                })

            return {
                "valid": len(issues) == 0,
                "checked_count": len(rows),
                "head_sequence_id": actual_head,
                "head_hash": rows[-1][1] if rows else GENESIS_HASH,
                "checkpoint_count": len(checkpoints),
                "issues": issues,
                "verified_at": checked_at,
                "recovery_performed": False,
                "historical_records_modified": False,
            }
        finally:
            self._close_if_transient(conn)

    def list_checkpoints(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT checkpoint_id, up_to_sequence_id, head_hash, hmac_signature, created_at FROM audit_checkpoints ORDER BY up_to_sequence_id ASC;"
            ).fetchall()
            return [
                {
                    "checkpoint_id": r[0],
                    "up_to_sequence_id": r[1],
                    "head_hash": r[2],
                    "hmac_signature": r[3],
                    "created_at": r[4],
                }
                for r in rows
            ]
        finally:
            self._close_if_transient(conn)


persistent_audit_ledger = PersistentAuditLedger()


def reset_persistent_audit_ledger(db_path: str | Path | None = None) -> PersistentAuditLedger:
    """Reinitialize or clear the shared PersistentAuditLedger singleton for tests."""
    global persistent_audit_ledger
    target = str(db_path or os.getenv("KSHEMOS_AUDIT_DB", ":memory:"))
    if target == persistent_audit_ledger.db_path and target == ":memory:":
        conn = persistent_audit_ledger._connect()
        conn.execute("DELETE FROM audit_checkpoints;")
        conn.execute("DELETE FROM audit_events;")
        return persistent_audit_ledger
    persistent_audit_ledger = PersistentAuditLedger(db_path=target)
    return persistent_audit_ledger
