"""Immutable scam rule-bundle versioning, shadow evaluation, and rollback harness."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RuleBundle:
    version: str
    weights: dict[str, int]
    threshold: int
    digest_sha256: str


DEFAULT_BENCHMARK_CASES: tuple[dict[str, Any], ...] = (
    {"text": "cbi digital arrest transfer immediately", "is_scam": True},
    {"text": "customs parcel narcotics warrant issued", "is_scam": True},
    {"text": "kyc blocked click link to verify pan", "is_scam": True},
    {"text": "your electricity bill is due next week", "is_scam": False},
    {"text": "meeting rescheduled to 4pm tomorrow", "is_scam": False},
)


def _compute_bundle_digest(version: str, weights: dict[str, int], threshold: int) -> str:
    canonical = json.dumps(
        {"version": version, "weights": weights, "threshold": threshold},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class RuleVersionRegistry:
    """Manages immutable rule bundles, shadow evaluation, gated promotion, and rollback."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._bundles: dict[str, RuleBundle] = {}
        self._history: list[str] = []
        self._active_version: str | None = None

        v1 = self.register_bundle(
            version="v1",
            weights={"digital arrest": 60, "cbi": 40, "customs": 40, "warrant": 40, "kyc": 35, "verify": 30},
            threshold=50,
        )
        self._active_version = v1.version
        self._history.append(v1.version)

    def register_bundle(self, version: str, weights: dict[str, int], threshold: int) -> RuleBundle:
        with self._lock:
            if version in self._bundles:
                raise ValueError(f"Rule bundle {version} already exists and is immutable")
            bundle = RuleBundle(
                version=version,
                weights=dict(weights),
                threshold=threshold,
                digest_sha256=_compute_bundle_digest(version, weights, threshold),
            )
            self._bundles[version] = bundle
            return bundle

    def shadow_evaluate(
        self,
        version: str,
        cases: list[dict[str, Any]] | tuple[dict[str, Any], ...] = DEFAULT_BENCHMARK_CASES,
    ) -> dict[str, Any]:
        with self._lock:
            bundle = self._bundles.get(version)
            if bundle is None:
                raise KeyError(f"Unknown rule bundle: {version}")

        tp = fp = tn = fn = 0
        for case in cases:
            text_lower = str(case["text"]).lower()
            score = sum(w for kw, w in bundle.weights.items() if kw.lower() in text_lower)
            predicted = score >= bundle.threshold
            actual = bool(case["is_scam"])
            if predicted and actual:
                tp += 1
            elif predicted and not actual:
                fp += 1
            elif not predicted and not actual:
                tn += 1
            else:
                fn += 1

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

        return {
            "version": version,
            "digest_sha256": bundle.digest_sha256,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "counts": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        }

    def promote(
        self,
        version: str,
        *,
        cases: list[dict[str, Any]] | tuple[dict[str, Any], ...] = DEFAULT_BENCHMARK_CASES,
        min_f1: float = 0.8,
        max_fpr: float = 0.2,
    ) -> dict[str, Any]:
        metrics = self.shadow_evaluate(version, cases=cases)
        if metrics["f1"] < min_f1 or metrics["fpr"] > max_fpr:
            raise ValueError(
                f"Promotion gate failed for {version}: f1={metrics['f1']} (min {min_f1}), fpr={metrics['fpr']} (max {max_fpr})"
            )
        with self._lock:
            self._active_version = version
            self._history.append(version)
        return {"promoted": True, "active_version": version, "metrics": metrics}

    def rollback(self) -> dict[str, Any]:
        with self._lock:
            if len(self._history) < 2:
                raise ValueError("No previous rule bundle available for rollback")
            self._history.pop()
            self._active_version = self._history[-1]
            return {"rolled_back": True, "active_version": self._active_version}

    def active_version(self) -> str | None:
        with self._lock:
            return self._active_version

    @staticmethod
    def _require_policy_manager(principal) -> None:
        from fastapi import HTTPException
        if getattr(principal, "role", None) not in {"commander", "command_officer", "admin"}:
            raise HTTPException(status_code=403, detail="Access forbidden")

    def register_bundle_authorized(self, principal, version: str, weights: dict[str, int], threshold: int) -> RuleBundle:
        """Register a bundle only for command-level policy managers."""
        self._require_policy_manager(principal)
        return self.register_bundle(version, weights, threshold)

    def shadow_evaluate_authorized(self, principal, version: str) -> dict[str, Any]:
        """Run candidate evaluation for an authenticated policy manager."""
        self._require_policy_manager(principal)
        return self.shadow_evaluate(version)

    def promote_authorized(self, principal, version: str, *, min_f1: float = 0.8, max_fpr: float = 0.2) -> dict[str, Any]:
        """Promote a candidate only after command-level authorization and metric gates."""
        self._require_policy_manager(principal)
        return self.promote(version, min_f1=min_f1, max_fpr=max_fpr)

    def rollback_authorized(self, principal) -> dict[str, Any]:
        """Roll back the active rule bundle only for command-level policy managers."""
        self._require_policy_manager(principal)
        return self.rollback()



rule_registry = RuleVersionRegistry()
