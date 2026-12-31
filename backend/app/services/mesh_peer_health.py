"""Regional threat mesh peer health scoring and anti-flapping quarantine circuit breaker."""

from __future__ import annotations

import threading
import time
from typing import Any


class MeshPeerHealthMonitor:
    """Tracks peer error rates and staleness with deterministic quarantine circuit breaking."""

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        recovery_heartbeats: int = 2,
        stale_after_seconds: float = 300.0,
    ) -> None:
        self.failure_threshold = max(1, int(failure_threshold))
        self.recovery_heartbeats = max(1, int(recovery_heartbeats))
        self.stale_after_seconds = max(1.0, float(stale_after_seconds))
        self._lock = threading.RLock()
        self._peers: dict[str, dict[str, Any]] = {}

    def reset(self) -> None:
        with self._lock:
            self._peers.clear()

    def _get_or_create(self, peer_id: str, now_ts: float) -> dict[str, Any]:
        pid = (peer_id or "").strip().lower()
        if not pid:
            raise ValueError("peer_id is required")
        return self._peers.setdefault(
            pid,
            {
                "peer_id": pid,
                "success_count": 0,
                "error_count": 0,
                "consecutive_failures": 0,
                "consecutive_successes": 0,
                "last_seen_ts": now_ts,
                "status": "healthy",
                "quarantined_reason": None,
            },
        )

    def record_heartbeat(
        self,
        peer_id: str,
        *,
        healthy: bool,
        reason: str | None = None,
        now_ts: float | None = None,
    ) -> dict[str, Any]:
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            peer = self._get_or_create(peer_id, ts)
            peer["last_seen_ts"] = ts
            if healthy:
                peer["success_count"] += 1
                peer["consecutive_failures"] = 0
                peer["consecutive_successes"] += 1
                if peer["status"] == "quarantined" and peer["consecutive_successes"] >= self.recovery_heartbeats:
                    peer["status"] = "healthy"
                    peer["quarantined_reason"] = None
            else:
                peer["error_count"] += 1
                peer["consecutive_successes"] = 0
                peer["consecutive_failures"] += 1
                if peer["consecutive_failures"] >= self.failure_threshold:
                    peer["status"] = "quarantined"
                    peer["quarantined_reason"] = reason or "consecutive_failures_exceeded"
            return self._snapshot(peer, ts)

    def release_peer(self, peer_id: str, *, now_ts: float | None = None) -> dict[str, Any]:
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            peer = self._get_or_create(peer_id, ts)
            peer["status"] = "healthy"
            peer["quarantined_reason"] = None
            peer["consecutive_failures"] = 0
            peer["last_seen_ts"] = ts
            return self._snapshot(peer, ts)

    def _snapshot(self, peer: dict[str, Any], now_ts: float) -> dict[str, Any]:
        total = peer["success_count"] + peer["error_count"]
        error_rate = peer["error_count"] / total if total else 0.0
        age_s = max(0.0, now_ts - peer["last_seen_ts"])
        stale = age_s > self.stale_after_seconds
        effective_status = "quarantined" if (peer["status"] == "quarantined" or stale) else "healthy"
        health_score = round(max(0.0, min(100.0, 100.0 * (1.0 - error_rate) - (30.0 if stale else 0.0))), 2)
        return {
            "peer_id": peer["peer_id"],
            "status": effective_status,
            "eligible_for_sync": effective_status == "healthy",
            "health_score": health_score,
            "error_rate": round(error_rate, 4),
            "age_seconds": round(age_s, 2),
            "stale": stale,
            "quarantined_reason": "stale_feed" if (stale and peer["status"] != "quarantined") else peer["quarantined_reason"],
        }

    def list_peers(self, *, now_ts: float | None = None) -> list[dict[str, Any]]:
        ts = time.time() if now_ts is None else float(now_ts)
        with self._lock:
            return [self._snapshot(peer, ts) for _, peer in sorted(self._peers.items())]


mesh_peer_health_monitor = MeshPeerHealthMonitor()
