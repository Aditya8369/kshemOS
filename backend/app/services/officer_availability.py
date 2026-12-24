import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "officer_availability.db"

VALID_STATUSES = {"Available", "Busy", "Unavailable"}


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS officer_availability (
                officer_id TEXT PRIMARY KEY,
                status TEXT NOT NULL CHECK (
                    status IN ('Available', 'Busy', 'Unavailable')
                ),
                updated_at TEXT NOT NULL
            )
        """)


def register_officer(officer_id, status="Available"):
    officer_id = officer_id.strip() if officer_id else ""

    if not officer_id:
        raise ValueError("Officer ID is required")

    if status not in VALID_STATUSES:
        raise ValueError("Invalid availability status")

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute("""
            INSERT OR IGNORE INTO officer_availability
            (officer_id, status, updated_at)
            VALUES (?, ?, ?)
        """, (officer_id, status, timestamp))

    return get_availability(officer_id)


def get_availability(officer_id):
    with get_connection() as connection:
        row = connection.execute("""
            SELECT officer_id, status, updated_at
            FROM officer_availability
            WHERE officer_id = ?
        """, (officer_id,)).fetchone()

    return dict(row) if row else None


def list_availability():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT officer_id, status, updated_at
            FROM officer_availability
            ORDER BY officer_id
        """).fetchall()

    return [dict(row) for row in rows]


def update_availability(officer_id, status):
    if status not in VALID_STATUSES:
        raise ValueError("Invalid availability status")

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE officer_availability
            SET status = ?, updated_at = ?
            WHERE officer_id = ?
        """, (status, timestamp, officer_id))

        if cursor.rowcount == 0:
            return None

        row = connection.execute("""
            SELECT officer_id, status, updated_at
            FROM officer_availability
            WHERE officer_id = ?
        """, (officer_id,)).fetchone()

    return dict(row)


def reset():
    with get_connection() as connection:
        connection.execute("DELETE FROM officer_availability")


initialize_database()
