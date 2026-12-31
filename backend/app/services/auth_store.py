"""Durable SQLite-backed store for JTI revocations and sliding-window rate limits."""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path


def _default_db_path() -> str:
    """Durable default: the shared DATABASE_URL sqlite file (fail-open :memory: only if explicit)."""
    from app.services.persistence import database_url

    url = database_url() or ""
    if url.startswith("sqlite:///"):
        path = url[len("sqlite:///"):]
        if path and path != ":memory:":
            return path
    return "kshemos.db"


class PersistentAuthStore:
    """Thread-safe, WAL-backed SQLite store for revoked JTIs and rate-limit events."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        resolved = db_path if db_path is not None else (os.getenv("KSHEMOS_AUTH_DB") or _default_db_path())
        self.db_path = str(resolved)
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

    def _close_if_transient(self, conn: sqlite3.Connection) -> None:
        if self._shared_conn is None:
            conn.close()

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS revoked_jtis (
                    jti TEXT PRIMARY KEY,
                    expires_at REAL NOT NULL,
                    revoked_at REAL NOT NULL,
                    revoked_by TEXT NOT NULL DEFAULT ''
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rate_limit_hits (
                    key TEXT NOT NULL,
                    ts REAL NOT NULL
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_rate_limit_key_ts
                ON rate_limit_hits(key, ts);
                """
            )
        finally:
            self._close_if_transient(conn)

    def revoke_jti(
        self,
        jti: str,
        expires_at: float,
        now: float | None = None,
        revoked_by: str = "",
    ) -> None:
        t = time.time() if now is None else float(now)
        with self._lock:
            for attempt in range(6):
                conn = self._connect()
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute("DELETE FROM revoked_jtis WHERE expires_at <= ?;", (t,))
                    conn.execute(
                        """
                        INSERT INTO revoked_jtis (jti, expires_at, revoked_at, revoked_by)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT(jti) DO UPDATE SET
                            expires_at = excluded.expires_at,
                            revoked_at = excluded.revoked_at,
                            revoked_by = excluded.revoked_by;
                        """,
                        (jti, float(expires_at), t, revoked_by),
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
                    self._close_if_transient(conn)

    def is_jti_revoked(self, jti: str, now: float | None = None) -> bool:
        t = time.time() if now is None else float(now)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM revoked_jtis WHERE expires_at <= ?;", (t,))
                row = conn.execute(
                    "SELECT 1 FROM revoked_jtis WHERE jti = ? AND expires_at > ? LIMIT 1;",
                    (jti, t),
                ).fetchone()
                conn.execute("COMMIT;")
                return row is not None
            except sqlite3.Error:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._close_if_transient(conn)

    def check_rate_limit(
        self,
        key: str,
        *,
        max_requests: int,
        window_seconds: float,
        now: float | None = None,
    ) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        t = time.monotonic() if now is None else float(now)
        cutoff = t - float(window_seconds)
        with self._lock:
            for attempt in range(6):
                conn = self._connect()
                try:
                    conn.execute("BEGIN IMMEDIATE;")
                    conn.execute(
                        "DELETE FROM rate_limit_hits WHERE key = ? AND ts <= ?;",
                        (key, cutoff),
                    )
                    rows = conn.execute(
                        "SELECT ts FROM rate_limit_hits WHERE key = ? ORDER BY ts ASC;",
                        (key,),
                    ).fetchall()
                    if len(rows) >= max_requests:
                        oldest = float(rows[0][0])
                        retry_after = max(1, int((oldest + window_seconds) - t) + 1)
                        conn.execute("COMMIT;")
                        return False, 0, retry_after
                    conn.execute(
                        "INSERT INTO rate_limit_hits (key, ts) VALUES (?, ?);",
                        (key, t),
                    )
                    conn.execute("COMMIT;")
                    remaining = max(0, max_requests - (len(rows) + 1))
                    return True, remaining, 0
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
                    self._close_if_transient(conn)

    def reset(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute("DELETE FROM revoked_jtis;")
                conn.execute("DELETE FROM rate_limit_hits;")
                conn.execute("COMMIT;")
            finally:
                self._close_if_transient(conn)
