"""Durable immutable scam rule-bundle versioning, shadow evaluation diff ledger & CAS rollback."""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import and_, create_engine, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.services.persistence import Base, get_session
from app.services.rule_versioning_models import (
    RuleBundleRow,
    RulePromotionHistoryRow,
    RuleRegistryMetaRow,
    RuleShadowDiffRow,
)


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


def _input_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class RuleVersionConflictError(ValueError):
    """Raised when a promote/rollback supplies a stale expected_pointer_version."""


class RuleVersionRegistry:
    """Durable, immutable rule-bundle registry with shadow diff ledger and CAS promotion/rollback."""

    def __init__(self, database_url: str | None = None) -> None:
        self._lock = threading.RLock()
        self._engine = None
        self._session_factory = None
        self._schema_ready = False
        if database_url:
            connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
            self._engine = create_engine(database_url, connect_args=connect_args, future=True)
            self._session_factory = sessionmaker(bind=self._engine, autoflush=False, autocommit=False, expire_on_commit=False)
            self._ensure_schema()

    def _ensure_schema(self) -> None:
        tables = [
            RuleBundleRow.__table__,
            RuleRegistryMetaRow.__table__,
            RulePromotionHistoryRow.__table__,
            RuleShadowDiffRow.__table__,
        ]
        if self._engine is not None and self._schema_ready:
            return
        with self._lock:
            if self._schema_ready:
                return
            if self._engine is not None:
                Base.metadata.create_all(bind=self._engine, tables=tables)
            else:
                try:
                    with get_session() as session:
                        Base.metadata.create_all(bind=session.get_bind(), tables=tables)
                except RuntimeError:
                    self._engine = create_engine(
                        "sqlite:///:memory:",
                        connect_args={"check_same_thread": False},
                        poolclass=StaticPool,
                        future=True,
                    )
                    self._session_factory = sessionmaker(
                        bind=self._engine,
                        autoflush=False,
                        autocommit=False,
                        expire_on_commit=False,
                    )
                    Base.metadata.create_all(bind=self._engine, tables=tables)
            self._schema_ready = True
            self._seed_default_v1()

    def _open_session(self):
        self._ensure_schema()
        if self._session_factory is not None:
            return self._session_factory()
        return get_session()

    def _seed_default_v1(self) -> None:
        now = datetime.now(timezone.utc)
        weights = {"digital arrest": 60, "cbi": 40, "customs": 40, "warrant": 40, "kyc": 35, "verify": 30}
        session = self._session_factory() if self._session_factory is not None else get_session()
        with session:
            if session.get(RuleBundleRow, "v1") is None:
                session.add(
                    RuleBundleRow(
                        version="v1",
                        weights=weights,
                        threshold=50,
                        digest_sha256=_compute_bundle_digest("v1", weights, 50),
                        created_at=now,
                    )
                )
            if session.get(RuleRegistryMetaRow, "default") is None:
                session.add(
                    RuleRegistryMetaRow(
                        registry_id="default",
                        active_version="v1",
                        pointer_version=1,
                        updated_at=now,
                    )
                )
                session.add(
                    RulePromotionHistoryRow(
                        version="v1",
                        action="INITIAL",
                        actor_id="system",
                        promoted_at=now,
                    )
                )
            session.commit()

    @staticmethod
    def _row_to_bundle(row: RuleBundleRow) -> RuleBundle:
        return RuleBundle(
            version=row.version,
            weights=dict(row.weights),
            threshold=row.threshold,
            digest_sha256=row.digest_sha256,
        )

    def register_bundle(self, version: str, weights: dict[str, int], threshold: int) -> RuleBundle:
        now = datetime.now(timezone.utc)
        digest = _compute_bundle_digest(version, weights, threshold)
        with self._lock, self._open_session() as session:
            if session.get(RuleBundleRow, version) is not None:
                raise ValueError(f"Rule bundle {version} already exists and is immutable")
            row = RuleBundleRow(
                version=version,
                weights=dict(weights),
                threshold=threshold,
                digest_sha256=digest,
                created_at=now,
            )
            session.add(row)
            session.commit()
            return self._row_to_bundle(row)

    def verify_bundle_integrity(self, version: str) -> dict[str, Any]:
        with self._lock, self._open_session() as session:
            row = session.get(RuleBundleRow, version)
            if row is None:
                raise KeyError(f"Unknown rule bundle: {version}")
            computed = _compute_bundle_digest(row.version, dict(row.weights), row.threshold)
            return {
                "version": row.version,
                "stored_digest_sha256": row.digest_sha256,
                "computed_digest_sha256": computed,
                "verified": computed == row.digest_sha256,
            }

    def shadow_evaluate(
        self,
        version: str,
        cases: list[dict[str, Any]] | tuple[dict[str, Any], ...] = DEFAULT_BENCHMARK_CASES,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            bundle_row = session.get(RuleBundleRow, version)
            if bundle_row is None:
                raise KeyError(f"Unknown rule bundle: {version}")
            bundle = self._row_to_bundle(bundle_row)
            meta = session.get(RuleRegistryMetaRow, "default")
            baseline_ver = meta.active_version if meta and meta.active_version else version
            baseline_row = session.get(RuleBundleRow, baseline_ver)
            baseline = self._row_to_bundle(baseline_row) if baseline_row else bundle

            tp = fp = tn = fn = divergences = 0
            for case in cases:
                text = str(case["text"])
                text_lower = text.lower()
                cand_score = sum(w for kw, w in bundle.weights.items() if kw.lower() in text_lower)
                base_score = sum(w for kw, w in baseline.weights.items() if kw.lower() in text_lower)
                predicted = cand_score >= bundle.threshold
                base_predicted = base_score >= baseline.threshold
                actual = bool(case["is_scam"])
                if predicted != base_predicted:
                    divergences += 1
                    session.add(
                        RuleShadowDiffRow(
                            baseline_version=baseline.version,
                            candidate_version=bundle.version,
                            input_digest_sha256=_input_digest(text),
                            baseline_predicted=base_predicted,
                            candidate_predicted=predicted,
                            score_delta=cand_score - base_score,
                            evaluated_at=now,
                        )
                    )
                if predicted and actual:
                    tp += 1
                elif predicted and not actual:
                    fp += 1
                elif not predicted and not actual:
                    tn += 1
                else:
                    fn += 1
            session.commit()

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

        return {
            "version": version,
            "baseline_version": baseline.version,
            "digest_sha256": bundle.digest_sha256,
            "divergences": divergences,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "fpr": round(fpr, 4),
            "counts": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        }

    def list_shadow_diffs(self, candidate_version: str, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock, self._open_session() as session:
            rows = session.execute(
                select(RuleShadowDiffRow)
                .where(RuleShadowDiffRow.candidate_version == candidate_version)
                .order_by(RuleShadowDiffRow.evaluated_at.desc())
                .limit(max(1, min(limit, 500)))
            ).scalars().all()
            return [
                {
                    "baseline_version": r.baseline_version,
                    "candidate_version": r.candidate_version,
                    "input_digest_sha256": r.input_digest_sha256,
                    "baseline_predicted": bool(r.baseline_predicted),
                    "candidate_predicted": bool(r.candidate_predicted),
                    "score_delta": r.score_delta,
                    "evaluated_at": r.evaluated_at.isoformat(),
                }
                for r in rows
            ]

    def promote(
        self,
        version: str,
        *,
        cases: list[dict[str, Any]] | tuple[dict[str, Any], ...] = DEFAULT_BENCHMARK_CASES,
        min_f1: float = 0.8,
        max_fpr: float = 0.2,
        actor_id: str = "system",
        expected_pointer_version: int | None = None,
    ) -> dict[str, Any]:
        metrics = self.shadow_evaluate(version, cases=cases)
        if metrics["f1"] < min_f1 or metrics["fpr"] > max_fpr:
            raise ValueError(
                f"Promotion gate failed for {version}: f1={metrics['f1']} (min {min_f1}), fpr={metrics['fpr']} (max {max_fpr})"
            )
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            meta = session.get(RuleRegistryMetaRow, "default")
            assert meta is not None
            if expected_pointer_version is not None and meta.pointer_version != expected_pointer_version:
                raise RuleVersionConflictError(
                    f"Pointer version conflict: expected {expected_pointer_version}, actual {meta.pointer_version}"
                )
            current_ptr = int(meta.pointer_version)
            next_ptr = current_ptr + 1
            res = session.execute(
                update(RuleRegistryMetaRow)
                .where(
                    and_(
                        RuleRegistryMetaRow.registry_id == "default",
                        RuleRegistryMetaRow.pointer_version == current_ptr,
                    )
                )
                .values(active_version=version, pointer_version=next_ptr, updated_at=now)
            )
            if (res.rowcount or 0) != 1:
                raise RuleVersionConflictError("Concurrent promotion conflict")
            session.add(
                RulePromotionHistoryRow(
                    version=version,
                    action="PROMOTE",
                    actor_id=actor_id,
                    f1=metrics["f1"],
                    fpr=metrics["fpr"],
                    promoted_at=now,
                )
            )
            session.commit()
            return {"promoted": True, "active_version": version, "pointer_version": next_ptr, "metrics": metrics}

    def rollback(self, *, actor_id: str = "system", expected_pointer_version: int | None = None) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        with self._lock, self._open_session() as session:
            meta = session.get(RuleRegistryMetaRow, "default")
            assert meta is not None
            if expected_pointer_version is not None and meta.pointer_version != expected_pointer_version:
                raise RuleVersionConflictError(
                    f"Pointer version conflict: expected {expected_pointer_version}, actual {meta.pointer_version}"
                )
            history = session.execute(
                select(RulePromotionHistoryRow).order_by(RulePromotionHistoryRow.seq.desc()).limit(10)
            ).scalars().all()
            current_active = meta.active_version
            target = next((h.version for h in history if h.version != current_active), None)
            if target is None:
                raise ValueError("No previous rule bundle available for rollback")
            current_ptr = int(meta.pointer_version)
            next_ptr = current_ptr + 1
            res = session.execute(
                update(RuleRegistryMetaRow)
                .where(
                    and_(
                        RuleRegistryMetaRow.registry_id == "default",
                        RuleRegistryMetaRow.pointer_version == current_ptr,
                    )
                )
                .values(active_version=target, pointer_version=next_ptr, updated_at=now)
            )
            if (res.rowcount or 0) != 1:
                raise RuleVersionConflictError("Concurrent rollback conflict")
            session.add(
                RulePromotionHistoryRow(
                    version=target,
                    action="ROLLBACK",
                    actor_id=actor_id,
                    promoted_at=now,
                )
            )
            session.commit()
            return {"rolled_back": True, "active_version": target, "pointer_version": next_ptr}

    def active_version(self) -> str | None:
        with self._lock, self._open_session() as session:
            meta = session.get(RuleRegistryMetaRow, "default")
            return meta.active_version if meta else None

    @staticmethod
    def _require_policy_manager(principal) -> None:
        from fastapi import HTTPException
        if getattr(principal, "role", None) not in {"commander", "command_officer", "admin"}:
            raise HTTPException(status_code=403, detail="Access forbidden")

    def register_bundle_authorized(self, principal, version: str, weights: dict[str, int], threshold: int) -> RuleBundle:
        self._require_policy_manager(principal)
        return self.register_bundle(version, weights, threshold)

    def shadow_evaluate_authorized(self, principal, version: str) -> dict[str, Any]:
        self._require_policy_manager(principal)
        return self.shadow_evaluate(version)

    def promote_authorized(self, principal, version: str, *, min_f1: float = 0.8, max_fpr: float = 0.2) -> dict[str, Any]:
        self._require_policy_manager(principal)
        return self.promote(version, min_f1=min_f1, max_fpr=max_fpr, actor_id=getattr(principal, "subject", "system"))

    def rollback_authorized(self, principal) -> dict[str, Any]:
        self._require_policy_manager(principal)
        return self.rollback(actor_id=getattr(principal, "subject", "system"))


rule_registry = RuleVersionRegistry()
