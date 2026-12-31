"""Immutable, versioned registry for risk policies."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from typing import Any


class RiskPolicyError(ValueError):
    """Raised when a risk policy operation is invalid."""


@dataclass(frozen=True)
class PolicySnapshot:
    version: int
    scope: str
    content: str
    digest: str


class VersionedRiskPolicyRegistry:
    """Thread-safe registry with immutable policy snapshots."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._snapshots: dict[str, dict[int, PolicySnapshot]] = {}
        self._active: dict[str, int] = {}
        self._history: list[dict[str, Any]] = []

    @staticmethod
    def _validate(policy: dict[str, Any]) -> str:
        if not isinstance(policy, dict):
            raise RiskPolicyError("Policy must be a dictionary")

        if not isinstance(policy.get("rules"), list):
            raise RiskPolicyError("Policy must contain a rules list")

        for rule in policy["rules"]:
            if not isinstance(rule, dict):
                raise RiskPolicyError("Each rule must be an object")
            if not rule.get("name") or not rule.get("condition"):
                raise RiskPolicyError("Each rule needs a name and condition")

        return json.dumps(
            policy,
            sort_keys=True,
            separators=(",", ":"),
        )

    def publish(self, scope: str, policy: dict[str, Any]) -> PolicySnapshot:
        if not scope or not scope.strip():
            raise RiskPolicyError("Policy scope is required")

        content = self._validate(policy)
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

        with self._lock:
            versions = self._snapshots.setdefault(scope, {})
            version = max(versions, default=0) + 1

            snapshot = PolicySnapshot(
                version=version,
                scope=scope,
                content=content,
                digest=digest,
            )
            versions[version] = snapshot
            return snapshot

    def activate(
        self,
        scope: str,
        version: int,
        actor: str,
        reason: str,
        expected_active_version: int | None = None,
    ) -> PolicySnapshot:
        with self._lock:
            snapshot = self._get_verified(scope, version)

            current = self._active.get(scope)
            if current != expected_active_version:
                raise RiskPolicyError("Active policy version conflict")

            if not actor or not reason:
                raise RiskPolicyError("Actor and reason are required")

            self._active[scope] = version
            self._history.append({
                "scope": scope,
                "version": version,
                "previous_version": current,
                "actor": actor,
                "reason": reason,
                "action": "activate",
            })
            return snapshot

    def rollback(
        self,
        scope: str,
        version: int,
        actor: str,
        reason: str,
        expected_active_version: int | None = None,
    ) -> PolicySnapshot:
        with self._lock:
            snapshot = self._get_verified(scope, version)

            if self._active.get(scope) != expected_active_version:
                raise RiskPolicyError("Active policy version conflict")

            if not actor or not reason:
                raise RiskPolicyError("Actor and reason are required")

            previous = self._active.get(scope)
            self._active[scope] = version
            self._history.append({
                "scope": scope,
                "version": version,
                "previous_version": previous,
                "actor": actor,
                "reason": reason,
                "action": "rollback",
            })
            return snapshot

    def _get_verified(self, scope: str, version: int) -> PolicySnapshot:
        snapshot = self._snapshots.get(scope, {}).get(version)
        if snapshot is None:
            raise RiskPolicyError("Policy version not found")

        actual = hashlib.sha256(
            snapshot.content.encode("utf-8")
        ).hexdigest()

        if actual != snapshot.digest:
            raise RiskPolicyError("Policy snapshot integrity check failed")

        return snapshot

    def get_active(self, scope: str) -> PolicySnapshot:
        with self._lock:
            version = self._active.get(scope)
            if version is None:
                raise RiskPolicyError("No active policy")
            return self._get_verified(scope, version)

    def activation_history(self, scope: str) -> list[dict[str, Any]]:
        with self._lock:
            return [
                dict(item)
                for item in self._history
                if item["scope"] == scope
            ]


risk_policy_registry = VersionedRiskPolicyRegistry()
