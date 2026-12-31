"""Historical officer activity anomaly detection."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


class OfficerActivityAnomalyDetector:
    """Detect suspicious officer activity from historical audit events."""

    def __init__(
        self,
        *,
        max_accesses: int = 20,
        max_unique_resources: int = 10,
        ignored_actors: set[str] | None = None,
        ignored_actions: set[str] | None = None,
    ):
        if max_accesses < 1 or max_unique_resources < 1:
            raise ValueError("Thresholds must be positive.")

        self.max_accesses = max_accesses
        self.max_unique_resources = max_unique_resources
        self.ignored_actors = ignored_actors or set()
        self.ignored_actions = ignored_actions or set()

    def analyze(
        self, events: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Analyze historical events and return explainable alerts."""
        officers: dict[str, list[dict[str, Any]]] = defaultdict(list)

        for event in events:
            actor_id = str(event.get("actor_id") or "")
            if (
                not actor_id
                or event.get("actor_role") != "officer"
                or actor_id in self.ignored_actors
                or event.get("action") in self.ignored_actions
            ):
                continue
            officers[actor_id].append(event)

        alerts = []

        for actor_id, activity in officers.items():
            event_ids = [
                event.get("event_id")
                for event in activity
                if event.get("event_id")
            ]

            if len(activity) > self.max_accesses:
                alerts.append({
                    "actor_id": actor_id,
                    "anomaly_type": "excessive_access_frequency",
                    "severity": "high",
                    "observed": len(activity),
                    "threshold": self.max_accesses,
                    "explanation": (
                        f"Officer recorded {len(activity)} events, "
                        f"exceeding the configured threshold of "
                        f"{self.max_accesses}."
                    ),
                    "event_ids": event_ids,
                })

            resources = {
                (event.get("resource_type"), event.get("resource_id"))
                for event in activity
                if event.get("resource_type")
            }

            if len(resources) > self.max_unique_resources:
                alerts.append({
                    "actor_id": actor_id,
                    "anomaly_type": "abnormal_resource_access",
                    "severity": "high",
                    "observed": len(resources),
                    "threshold": self.max_unique_resources,
                    "explanation": (
                        f"Officer accessed {len(resources)} distinct "
                        f"resources, exceeding the configured threshold "
                        f"of {self.max_unique_resources}."
                    ),
                    "event_ids": event_ids,
                })

        return alerts
