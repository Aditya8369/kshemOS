"""Centralized feature flag lifecycle management."""

from __future__ import annotations

import copy
import os
import threading
import time
from typing import Any


class FeatureFlagError(ValueError):
    """Raised when a feature flag configuration is invalid."""


class FeatureFlagService:
    """Thread-safe feature flag registry with modification history."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._flags: dict[str, dict[str, Any]] = {}
        self._history: list[dict[str, Any]] = []

    @staticmethod
    def _validate_name(name: str) -> str:
        name = name.strip()
        if not name or len(name) > 100:
            raise FeatureFlagError("Invalid feature flag name")
        if not all(c.isalnum() or c in "_-." for c in name):
            raise FeatureFlagError("Feature flag name contains invalid characters")
        return name

    @staticmethod
    def _validate_environment(environment: str) -> str:
        environment = environment.strip().lower()
        if environment not in {"development", "staging", "production", "test"}:
            raise FeatureFlagError("Unsupported environment")
        return environment

    def set_flag(
        self,
        name: str,
        enabled: bool,
        environment: str = "development",
        actor: str = "system",
    ) -> dict[str, Any]:
        name = self._validate_name(name)
        environment = self._validate_environment(environment)

        if not isinstance(enabled, bool):
            raise FeatureFlagError("enabled must be a boolean")

        with self._lock:
            flag = self._flags.setdefault(
                name,
                {"name": name, "environments": {}},
            )
            previous = flag["environments"].get(environment)

            flag["environments"][environment] = enabled
            self._history.append({
                "flag": name,
                "environment": environment,
                "previous_value": previous,
                "new_value": enabled,
                "actor": actor,
                "timestamp": time.time(),
            })

            return copy.deepcopy(flag)

    def is_enabled(
        self,
        name: str,
        environment: str | None = None,
        default: bool = False,
    ) -> bool:
        name = self._validate_name(name)
        environment = self._validate_environment(
            environment or os.getenv("APP_ENV", "development")
        )

        with self._lock:
            flag = self._flags.get(name)
            if flag is None:
                return default
            return flag["environments"].get(environment, default)

    def list_flags(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(list(self._flags.values()))

    def history(self, name: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            events = self._history
            if name is not None:
                name = self._validate_name(name)
                events = [event for event in events if event["flag"] == name]
            return copy.deepcopy(events)


feature_flags = FeatureFlagService()
