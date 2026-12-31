"""System-wide health diagnostics."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from app.services.persistence import get_session


class SystemHealthService:
    def __init__(self) -> None:
        self.failures: list[dict[str, Any]] = []

    def _check_database(self) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with get_session() as session:
                session.execute(text("SELECT 1"))
            return {
                "status": "healthy",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }
        except Exception:
            self._record_failure("database")
            return {"status": "unhealthy"}

    def _record_failure(self, component: str) -> None:
        self.failures.append({
            "component": component,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self.failures = self.failures[-100:]

    def diagnostics(self) -> dict[str, Any]:
        database = self._check_database()
        return {
            "status": "healthy" if database["status"] == "healthy" else "unhealthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "components": {"database": database},
            "recent_failures": list(self.failures),
        }

    def liveness(self) -> dict[str, str]:
        return {"status": "alive"}

    def readiness(self) -> dict[str, Any]:
        result = self.diagnostics()
        return {
            "status": result["status"],
            "components": result["components"],
            "timestamp": result["timestamp"],
        }


system_health_service = SystemHealthService()
