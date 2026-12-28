from __future__ import annotations

import os
import sqlite3
import threading
import time
from pathlib import Path


class MaintenanceStore:
    def __init__(self):
        default_path = Path(__file__).resolve().parents[2] / "data" / "maintenance_mode.sqlite3"
        self.db_path = str(os.getenv("KSHEMOS_MAINTENANCE_DB", str(default_path)))
        self.lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self):
        return sqlite3.connect(self.db_path, timeout=30)

    def _init_db(self):
        with self.lock:
            conn = self._connect()
            try:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS maintenance_state (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        enabled INTEGER NOT NULL DEFAULT 0,
                        announcement TEXT NOT NULL DEFAULT '',
                        updated_at REAL,
                        updated_by TEXT NOT NULL DEFAULT ''
                    )
                """)
                conn.execute("""
                    INSERT OR IGNORE INTO maintenance_state (id, enabled)
                    VALUES (1, 0)
                """)
                conn.commit()
            finally:
                conn.close()

    def get_state(self):
        with self.lock:
            conn = self._connect()
            try:
                row = conn.execute("""
                    SELECT enabled, announcement, updated_at, updated_by
                    FROM maintenance_state WHERE id = 1
                """).fetchone()
            finally:
                conn.close()

        return {
            "enabled": bool(row[0]),
            "announcement": row[1],
            "updated_at": row[2],
            "updated_by": row[3],
        }

    def set_state(self, enabled: bool, announcement: str, actor: str):
        with self.lock:
            conn = self._connect()
            try:
                conn.execute("""
                    UPDATE maintenance_state
                    SET enabled = ?, announcement = ?, updated_at = ?, updated_by = ?
                    WHERE id = 1
                """, (int(enabled), announcement, time.time(), actor))
                conn.commit()
            finally:
                conn.close()
        return self.get_state()


maintenance_store = MaintenanceStore()
