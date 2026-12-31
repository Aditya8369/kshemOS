"""Lightweight performance monitoring for security detection modules."""

from __future__ import annotations

import math
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Any


class DetectionPerformanceMonitor:
    """Collect bounded, payload-free metrics and detect performance anomalies."""

    def __init__(
        self,
        *,
        window_seconds: int = 300,
        max_observations: int = 5000,
        latency_threshold_ms: float = 2000,
        failure_rate_threshold: float = 0.25,
        sensitivity: float = 2.5,
        min_baseline_observations: int = 5,
    ) -> None:
        self.window_seconds = max(1, window_seconds)
        self.max_observations = max(1, max_observations)
        self.latency_threshold_ms = max(0, latency_threshold_ms)
        self.failure_rate_threshold = min(
            1.0, max(0.0, failure_rate_threshold)
        )
        self.sensitivity = max(0.1, float(sensitivity))
        self.min_baseline_observations = max(2, int(min_baseline_observations))
        self._lock = threading.RLock()
        self._observations: dict[str, deque] = defaultdict(
            lambda: deque(maxlen=self.max_observations)
        )
        self._alerts: dict[str, dict[str, Any]] = {}

    def configure(
        self,
        *,
        latency_threshold_ms: float | None = None,
        failure_rate_threshold: float | None = None,
        sensitivity: float | None = None,
    ) -> None:
        with self._lock:
            if latency_threshold_ms is not None:
                self.latency_threshold_ms = max(0, latency_threshold_ms)
            if failure_rate_threshold is not None:
                self.failure_rate_threshold = min(
                    1.0, max(0.0, failure_rate_threshold)
                )
            if sensitivity is not None:
                self.sensitivity = max(0.1, float(sensitivity))

    def record(
        self,
        module: str,
        duration_ms: float,
        *,
        success: bool = True,
        available: bool = True,
        timestamp: float | None = None,
    ) -> dict[str, Any]:
        """Record one operation. Request payloads are never accepted or stored."""
        if not module or not module.strip():
            raise ValueError("module name is required")
        if duration_ms < 0:
            raise ValueError("duration_ms cannot be negative")

        now = time.time() if timestamp is None else float(timestamp)
        observation = {
            "timestamp": now,
            "duration_ms": float(duration_ms),
            "success": bool(success),
            "available": bool(available),
        }

        with self._lock:
            observations = self._observations[module.strip()]
            observations.append(observation)
            metrics = self._calculate(module.strip(), now)
            self._detect_anomalies(module.strip(), metrics, now, float(duration_ms))
            return metrics

    def _calculate(self, module: str, now: float) -> dict[str, Any]:
        cutoff = now - self.window_seconds
        samples = [
            item for item in self._observations[module]
            if item["timestamp"] >= cutoff
        ]

        total = len(samples)
        failures = sum(not item["success"] for item in samples)
        latencies = [item["duration_ms"] for item in samples]

        return {
            "module": module,
            "window_seconds": self.window_seconds,
            "observations": total,
            "average_latency_ms": (
                round(sum(latencies) / total, 2) if total else 0.0
            ),
            "max_latency_ms": max(latencies, default=0.0),
            "failure_count": failures,
            "failure_rate": round(failures / total, 4) if total else 0.0,
            "throughput_per_second": round(total / self.window_seconds, 4),
            "available": all(item["available"] for item in samples),
            "last_updated": now,
        }

    def _detect_anomalies(
        self, module: str, metrics: dict[str, Any], now: float,
        current_duration_ms: float,
    ) -> None:
        conditions = []

        if metrics["max_latency_ms"] > self.latency_threshold_ms:
            conditions.append("high_latency")

        if (
            metrics["observations"] > 0
            and metrics["failure_rate"] >= self.failure_rate_threshold
        ):
            conditions.append("high_failure_rate")

        if not metrics["available"]:
            conditions.append("module_unavailable")

        history = list(self._observations[module])[:-1]
        historical_latencies = [
            item["duration_ms"] for item in history
            if item["available"]
        ]

        if len(historical_latencies) >= self.min_baseline_observations:
            baseline = sum(historical_latencies) / len(historical_latencies)
            variance = sum(
                (value - baseline) ** 2 for value in historical_latencies
            ) / len(historical_latencies)
            deviation = math.sqrt(variance)
            threshold = max(deviation * self.sensitivity, baseline * 0.25)

            anomaly_type = None
            if current_duration_ms > baseline + threshold:
                anomaly_type = "baseline_latency_spike"
            elif current_duration_ms < max(0, baseline - threshold):
                anomaly_type = "baseline_latency_drop"

            if anomaly_type:
                key = f"{module}:{anomaly_type}"
                existing = self._alerts.get(key)
                details = {
                    "observed_latency_ms": round(current_duration_ms, 2),
                    "baseline_average_ms": round(baseline, 2),
                    "baseline_stddev_ms": round(deviation, 2),
                    "sensitivity": self.sensitivity,
                    "historical_samples": len(historical_latencies),
                }
                if existing and existing["status"] == "open":
                    existing["last_seen"] = now
                    existing["occurrences"] += 1
                    existing["evidence"] = details
                else:
                    self._alerts[key] = {
                        "id": str(uuid.uuid4()),
                        "module": module,
                        "type": anomaly_type,
                        "status": "open",
                        "created_at": now,
                        "last_seen": now,
                        "occurrences": 1,
                        "evidence": details,
                    }

        for condition in conditions:
            key = f"{module}:{condition}"
            existing = self._alerts.get(key)

            if existing and existing["status"] == "open":
                existing["last_seen"] = now
                existing["occurrences"] += 1
                continue

            self._alerts[key] = {
                "id": str(uuid.uuid4()),
                "module": module,
                "type": condition,
                "status": "open",
                "created_at": now,
                "last_seen": now,
                "occurrences": 1,
            }

    def get_metrics(
        self, module: str | None = None, *, timestamp: float | None = None
    ) -> list[dict[str, Any]]:
        now = time.time() if timestamp is None else float(timestamp)
        with self._lock:
            names = [module] if module else list(self._observations)
            return [
                self._calculate(name, now)
                for name in names if name in self._observations
            ]

    def list_alerts(
        self, status: str | None = None
    ) -> list[dict[str, Any]]:
        with self._lock:
            alerts = list(self._alerts.values())
            if status:
                alerts = [a for a in alerts if a["status"] == status]
            return [dict(alert) for alert in alerts]

    def acknowledge_alert(self, alert_id: str) -> dict[str, Any] | None:
        with self._lock:
            for alert in self._alerts.values():
                if alert["id"] == alert_id:
                    alert["status"] = "acknowledged"
                    alert["acknowledged_at"] = time.time()
                    return dict(alert)
        return None

    def dismiss_alert(self, alert_id: str) -> dict[str, Any] | None:
        with self._lock:
            for alert in self._alerts.values():
                if alert["id"] == alert_id:
                    alert["status"] = "dismissed"
                    alert["dismissed_at"] = time.time()
                    return dict(alert)
        return None

    def reset(self) -> None:
        with self._lock:
            self._observations.clear()
            self._alerts.clear()


detection_monitor = DetectionPerformanceMonitor()
