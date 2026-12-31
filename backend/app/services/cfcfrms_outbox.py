"""Durable transactional outbox, idempotency, circuit breaker, and DLQ for CFCFRMS (1930)."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


def compute_idempotency_key(incident_id: str, utr_number: str, beneficiary_ifsc: str) -> str:
    raw = f"{incident_id.strip()}:{utr_number.strip().upper()}:{beneficiary_ifsc.strip().upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CircuitBreaker:
    """Three-state circuit breaker (CLOSED -> OPEN -> HALF_OPEN)."""

    def __init__(self, failure_threshold: int = 3, cooldown_seconds: float = 30.0) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_seconds = max(0.01, cooldown_seconds)
        self._lock = threading.Lock()
        self.state = "CLOSED"
        self.failure_count = 0
        self.opened_at: float | None = None
        self._half_open_probe_in_flight = False

    def allow_request(self, now: float | None = None) -> bool:
        t = time.monotonic() if now is None else now
        with self._lock:
            if self.state == "CLOSED":
                return True
            if self.state == "OPEN":
                if self.opened_at is not None and (t - self.opened_at) >= self.cooldown_seconds:
                    self.state = "HALF_OPEN"
                    self._half_open_probe_in_flight = True
                    return True
                return False
            # HALF_OPEN: allow only one probe at a time
            if not self._half_open_probe_in_flight:
                self._half_open_probe_in_flight = True
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            self.state = "CLOSED"
            self.failure_count = 0
            self.opened_at = None
            self._half_open_probe_in_flight = False

    def record_failure(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        with self._lock:
            self._half_open_probe_in_flight = False
            if self.state == "HALF_OPEN":
                self.state = "OPEN"
                self.opened_at = t
                return
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = t

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self.state,
                "failure_count": self.failure_count,
                "failure_threshold": self.failure_threshold,
                "cooldown_seconds": self.cooldown_seconds,
            }


class CFCFRMSOutboxService:
    """SQLite-backed durable outbox with idempotency, exponential backoff, and DLQ."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        max_attempts: int = 3,
        circuit_breaker: CircuitBreaker | None = None,
        retry_base_delay_seconds: float = 5.0,
    ) -> None:
        self.db_path = str(db_path or os.getenv("KSHEMOS_OUTBOX_DB", ":memory:"))
        self.max_attempts = max(1, max_attempts)
        self.retry_base_delay_seconds = max(0.01, float(retry_base_delay_seconds))
        self.cb = circuit_breaker or CircuitBreaker()
        self._shared_conn: sqlite3.Connection | None = None
        if self.db_path == ":memory:":
            self._shared_conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._shared_conn is not None:
            return self._shared_conn
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL;")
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
                CREATE TABLE IF NOT EXISTS cfcfrms_outbox (
                    outbox_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    incident_id TEXT NOT NULL,
                    utr_number TEXT NOT NULL,
                    beneficiary_ifsc TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    acknowledgement_no TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    next_retry_at TEXT
                );
                """
            )
            columns = {
                row[1] for row in conn.execute(
                    "PRAGMA table_info(cfcfrms_outbox)"
                ).fetchall()
            }
            if "next_retry_at" not in columns:
                conn.execute(
                    "ALTER TABLE cfcfrms_outbox ADD COLUMN next_retry_at TEXT"
                )
            if "last_replayed_by" not in columns:
                conn.execute(
                    "ALTER TABLE cfcfrms_outbox ADD COLUMN last_replayed_by TEXT"
                )
            if "replayed_at" not in columns:
                conn.execute(
                    "ALTER TABLE cfcfrms_outbox ADD COLUMN replayed_at TEXT"
                )
        finally:
            self._close_if_transient(conn)

    def submit_or_deduplicate(
        self,
        incident_id: str,
        utr_number: str,
        beneficiary_ifsc: str,
        payload: dict[str, Any],
        sender: Callable[[dict[str, Any]], str] | None = None,
    ) -> dict[str, Any]:
        """Insert idempotently and dispatch through circuit breaker; retry or DLQ on failure."""
        idem_key = compute_idempotency_key(incident_id, utr_number, beneficiary_ifsc)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            existing = conn.execute(
                "SELECT outbox_id, status, attempts, last_error, acknowledgement_no, next_retry_at, payload_json FROM cfcfrms_outbox WHERE idempotency_key = ?;",
                (idem_key,),
            ).fetchone()
            canonical_payload = json.dumps(payload, sort_keys=True)
            if existing is not None:
                existing_payload = json.dumps(json.loads(existing[6]), sort_keys=True) if existing[6] else "{}"
                if canonical_payload != existing_payload:
                    raise ValueError("Idempotency key conflict: payload mismatch")
                return {
                    "outbox_id": existing[0],
                    "idempotency_key": idem_key,
                    "deduplicated": True,
                    "status": existing[1],
                    "attempts": existing[2],
                    "last_error": existing[3],
                    "acknowledgement_no": existing[4],
                    "next_retry_at": existing[5],
                }

            outbox_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO cfcfrms_outbox (
                    outbox_id, idempotency_key, incident_id, utr_number, beneficiary_ifsc,
                    payload_json, status, attempts, last_error, acknowledgement_no, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'PENDING', 0, NULL, NULL, ?, ?);
                """,
                (
                    outbox_id,
                    idem_key,
                    incident_id,
                    utr_number.upper(),
                    beneficiary_ifsc.upper(),
                    json.dumps(payload, sort_keys=True),
                    now_iso,
                    now_iso,
                ),
            )
        finally:
            self._close_if_transient(conn)

        return self._dispatch(outbox_id, payload, sender=sender)

    def _dispatch(
        self,
        outbox_id: str,
        payload: dict[str, Any],
        sender: Callable[[dict[str, Any]], str] | None = None,
    ) -> dict[str, Any]:
        dispatch_fn = sender or (lambda p: f"ACK-1930-{outbox_id[:8].upper()}")

        if not self.cb.allow_request():
            retry_at = datetime.now(timezone.utc).timestamp() + self.retry_base_delay_seconds
            self._update_record(
                outbox_id,
                status="RETRYING",
                increment_attempt=False,
                last_error="circuit_open",
                next_retry_at=datetime.fromtimestamp(
                    retry_at, timezone.utc
                ).isoformat(),
            )
            return self.get_record(outbox_id)

        try:
            ack_no = dispatch_fn(payload)
            self.cb.record_success()
            self._update_record(outbox_id, status="SUBMITTED", increment_attempt=True, acknowledgement_no=ack_no)
        except Exception as exc:
            self.cb.record_failure()
            rec = self.get_record(outbox_id)
            next_attempts = rec["attempts"] + 1
            next_status = "DEAD_LETTER" if next_attempts >= self.max_attempts else "RETRYING"
            retry_at = None
            if next_status == "RETRYING":
                delay = self.retry_base_delay_seconds * (2 ** (next_attempts - 1))
                retry_at = datetime.fromtimestamp(
                    datetime.now(timezone.utc).timestamp() + delay,
                    timezone.utc,
                ).isoformat()
            self._update_record(
                outbox_id,
                status=next_status,
                increment_attempt=True,
                last_error=str(exc),
                next_retry_at=retry_at,
            )
        return self.get_record(outbox_id)

    def _update_record(
        self,
        outbox_id: str,
        *,
        status: str,
        increment_attempt: bool,
        last_error: str | None = None,
        acknowledgement_no: str | None = None,
        next_retry_at: str | None = None,
    ) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            if increment_attempt:
                conn.execute(
                    """
                    UPDATE cfcfrms_outbox
                    SET status = ?, attempts = attempts + 1, last_error = ?, acknowledgement_no = COALESCE(?, acknowledgement_no), updated_at = ?, next_retry_at = ?
                    WHERE outbox_id = ?;
                    """,
                    (status, last_error, acknowledgement_no, now_iso, next_retry_at, outbox_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE cfcfrms_outbox
                    SET status = ?, last_error = ?, updated_at = ?, next_retry_at = ?
                    WHERE outbox_id = ?;
                    """,
                    (status, last_error, now_iso, next_retry_at, outbox_id),
                )
        finally:
            self._close_if_transient(conn)

    def get_record(self, outbox_id: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT outbox_id, idempotency_key, incident_id, utr_number, beneficiary_ifsc,
                       payload_json, status, attempts, last_error, acknowledgement_no,
                       next_retry_at, last_replayed_by, replayed_at
                FROM cfcfrms_outbox WHERE outbox_id = ?;
                """,
                (outbox_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown outbox_id: {outbox_id}")
            return {
                "outbox_id": row[0],
                "idempotency_key": row[1],
                "incident_id": row[2],
                "utr_number": row[3],
                "beneficiary_ifsc": row[4],
                "payload": json.loads(row[5]),
                "status": row[6],
                "attempts": row[7],
                "last_error": row[8],
                "acknowledgement_no": row[9],
                "next_retry_at": row[10],
                "last_replayed_by": row[11] if len(row) > 11 else None,
                "replayed_at": row[12] if len(row) > 12 else None,
                "deduplicated": False,
            }
        finally:
            self._close_if_transient(conn)

    def list_dlq(self) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT outbox_id, incident_id, utr_number, attempts, last_error, updated_at FROM cfcfrms_outbox WHERE status = 'DEAD_LETTER' ORDER BY updated_at DESC;"
            ).fetchall()
            return [
                {
                    "outbox_id": r[0],
                    "incident_id": r[1],
                    "utr_number": r[2],
                    "attempts": r[3],
                    "last_error": r[4],
                    "updated_at": r[5],
                }
                for r in rows
            ]
        finally:
            self._close_if_transient(conn)

    def replay_dlq_item(
        self,
        outbox_id: str,
        sender: Callable[[dict[str, Any]], str] | None = None,
        actor_id: str = "",
    ) -> dict[str, Any]:
        rec = self.get_record(outbox_id)
        if rec["status"] not in ("DEAD_LETTER", "RETRYING"):
            raise RuntimeError(f"Outbox item {outbox_id} is in state {rec['status']}, cannot replay")
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = self._connect()
        try:
            cur = conn.execute(
                """
                UPDATE cfcfrms_outbox
                SET status = 'PENDING', next_retry_at = NULL, updated_at = ?,
                    last_replayed_by = ?, replayed_at = ?
                WHERE outbox_id = ? AND status IN ('DEAD_LETTER', 'RETRYING');
                """,
                (now_iso, actor_id or None, now_iso, outbox_id),
            )
            if cur.rowcount == 0:
                raise RuntimeError(f"Concurrent replay or invalid state for outbox_id: {outbox_id}")
        finally:
            self._close_if_transient(conn)
        return self._dispatch(outbox_id, rec["payload"], sender=sender)
