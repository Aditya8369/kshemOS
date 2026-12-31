"""Persistent, case-scoped temporary evidence access grants."""
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

_lock = threading.RLock()
_db_path = Path(os.getenv(
    "EVIDENCE_GRANTS_DB",
    str(Path(__file__).resolve().parents[2] / "data" / "evidence_access_grants.sqlite3"),
))
_db_path.parent.mkdir(parents=True, exist_ok=True)


def _connect():
    conn = sqlite3.connect(_db_path, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def _init():
    with _lock, _connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS evidence_access_grants (
                grant_id TEXT PRIMARY KEY,
                case_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                can_read INTEGER NOT NULL,
                can_download INTEGER NOT NULL,
                revoked_at INTEGER,
                revoked_by TEXT
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_eag_case ON evidence_access_grants(case_id)")
        db.commit()


_init()


def create(*, case_id, recipient_id, created_by, expires_at, can_read, can_download):
    if str(recipient_id).strip() == str(created_by).strip():
        raise ValueError("Grant creator cannot grant evidence access to themselves")

    now = int(time.time())
    if expires_at <= now:
        raise ValueError("Grant expiry must be in the future")
    if not can_read and not can_download:
        raise ValueError("At least one permission must be enabled")
    grant = {
        "grant_id": str(uuid.uuid4()),
        "case_id": case_id,
        "recipient_id": recipient_id,
        "created_by": created_by,
        "created_at": now,
        "expires_at": int(expires_at),
        "can_read": bool(can_read),
        "can_download": bool(can_download),
        "revoked_at": None,
        "revoked_by": None,
    }
    with _lock, _connect() as db:
        db.execute("""
            INSERT INTO evidence_access_grants
            VALUES (:grant_id,:case_id,:recipient_id,:created_by,:created_at,
                    :expires_at,:can_read,:can_download,NULL,NULL)
        """, {**grant, "can_read": int(grant["can_read"]),
              "can_download": int(grant["can_download"])})
        db.commit()
    return grant


def get(grant_id):
    with _lock, _connect() as db:
        row = db.execute(
            "SELECT * FROM evidence_access_grants WHERE grant_id = ?", (grant_id,)
        ).fetchone()
    return dict(row) if row else None


def revoke(grant_id, actor_id):
 feat/1307-evidence-access-grants

    """Revoke a grant once; repeated revocation returns False."""

    now = int(time.time())
    with _lock, _connect() as db:
        cur = db.execute("""
            UPDATE evidence_access_grants
            SET revoked_at = ?, revoked_by = ?
            WHERE grant_id = ? AND revoked_at IS NULL
        """, (now, actor_id, grant_id))
        db.commit()
        return cur.rowcount == 1


def list_expired():
    """Return grants that have expired but have not yet been revoked."""
    now = int(time.time())
    with _lock, _connect() as db:
        rows = db.execute("""
            SELECT * FROM evidence_access_grants
            WHERE expires_at <= ? AND revoked_at IS NULL
            ORDER BY expires_at ASC
        """, (now,)).fetchall()
    return [dict(row) for row in rows]


def validate(*, grant_id, case_id, recipient_id, permission):
    if permission not in ("read", "download"):
        return None, "invalid_permission"

    grant = get(grant_id)
    if not grant:
        return None, "not_found"
    if grant["case_id"] != case_id:
        return None, "case_mismatch"
    if grant["recipient_id"] != recipient_id:
        return None, "unauthorized"
    if grant["revoked_at"] is not None:
        return None, "revoked"
    if int(time.time()) >= grant["expires_at"]:
        return None, "expired"
    if not grant["can_" + permission]:
        return None, "permission_denied"
    return grant, None
