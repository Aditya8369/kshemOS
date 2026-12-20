"""Governed ML/rule model lifecycle, drift monitoring, and controlled rollout service."""
from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional


class LifecycleState(str, Enum):
    DRAFT = "draft"
    EVALUATED = "evaluated"
    APPROVED = "approved"
    CANARY = "canary"
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    ROLLED_BACK = "rolled_back"


@dataclass
class EvaluationMetrics:
    dataset_id: str
    dataset_provenance: str
    sample_size: int
    precision: float
    recall: float
    f1: float
    calibration_error: float
    confusion_counts: dict[str, int]
    evaluated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ModelVersionRecord:
    model_id: str
    version: str
    task: str
    artifact_digest: str
    feature_schema: list[str]
    owner: str
    state: LifecycleState = LifecycleState.DRAFT
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    canary_percent: int = 0
    evaluation: Optional[EvaluationMetrics] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class PredictionTelemetry:
    prediction_id: str
    model_id: str
    version: str
    task: str
    score: float
    reason_code: str
    timestamp: str
    verified_label: Optional[int] = None


@dataclass
class DriftAlert:
    alert_id: str
    task: str
    model_id: str
    version: str
    severity: str  # "warning" | "degradation"
    metric: str
    threshold: float
    observed_value: float
    sample_size: int
    message: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


DEFAULT_TASK_THRESHOLDS: dict[str, dict[str, float]] = {
    "scam_call": {"min_precision": 0.85, "min_recall": 0.80, "min_f1": 0.82, "max_ece": 0.08},
    "upi_fraud": {"min_precision": 0.88, "min_recall": 0.82, "min_f1": 0.85, "max_ece": 0.07},
    "smishing": {"min_precision": 0.84, "min_recall": 0.78, "min_f1": 0.81, "max_ece": 0.09},
}


class ModelLifecycleService:
    """Thread-safe in-memory governed model lifecycle registry and drift monitor."""

    def __init__(self, min_window_samples: int = 20) -> None:
        self._lock = threading.RLock()
        self._versions: dict[tuple[str, str], ModelVersionRecord] = {}
        self._telemetry: list[PredictionTelemetry] = []
        self._alerts: list[DriftAlert] = []
        self._audit_log: list[dict[str, Any]] = []
        self._task_thresholds = dict(DEFAULT_TASK_THRESHOLDS)
        self._min_window_samples = min_window_samples

    def _audit(self, actor: str, action: str, target: str, detail: dict[str, Any]) -> None:
        self._audit_log.append({
            "audit_id": f"AUD-{uuid.uuid4().hex[:10].upper()}",
            "actor": actor,
            "action": action,
            "target": target,
            "detail": detail,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def register_version(
        self,
        *,
        model_id: str,
        version: str,
        task: str,
        artifact_digest: str,
        feature_schema: list[str],
        owner: str,
    ) -> dict[str, Any]:
        if not artifact_digest or len(artifact_digest.strip()) < 16:
            raise ValueError("artifact_digest must be a valid cryptographic digest")
        key = (model_id, version)
        with self._lock:
            if key in self._versions:
                raise ValueError(f"Model {model_id}:{version} already exists")
            record = ModelVersionRecord(
                model_id=model_id,
                version=version,
                task=task,
                artifact_digest=artifact_digest.strip(),
                feature_schema=list(feature_schema),
                owner=owner,
            )
            self._versions[key] = record
            self._audit(owner, "register_version", f"{model_id}:{version}", {"task": task})
            return asdict(record)

    def record_evaluation(
        self,
        *,
        model_id: str,
        version: str,
        dataset_id: str,
        dataset_provenance: str,
        sample_size: int,
        precision: float,
        recall: float,
        f1: float,
        calibration_error: float,
        confusion_counts: dict[str, int],
        actor: str,
    ) -> dict[str, Any]:
        with self._lock:
            record = self._versions.get((model_id, version))
            if not record:
                raise KeyError(f"Model {model_id}:{version} not found")
            if sample_size <= 0:
                raise ValueError("sample_size must be positive")
            record.evaluation = EvaluationMetrics(
                dataset_id=dataset_id,
                dataset_provenance=dataset_provenance,
                sample_size=sample_size,
                precision=precision,
                recall=recall,
                f1=f1,
                calibration_error=calibration_error,
                confusion_counts=dict(confusion_counts),
            )
            record.state = LifecycleState.EVALUATED
            record.updated_at = datetime.now(timezone.utc).isoformat()
            self._audit(actor, "record_evaluation", f"{model_id}:{version}", {"dataset_id": dataset_id, "f1": f1})
            return asdict(record)

    def approve_version(self, *, model_id: str, version: str, reviewer: str, reviewer_role: str) -> dict[str, Any]:
        if reviewer_role not in {"supervisor", "ml_reviewer", "admin"}:
            raise PermissionError("Reviewer lacks authorization to approve model promotion")
        with self._lock:
            record = self._versions.get((model_id, version))
            if not record:
                raise KeyError(f"Model {model_id}:{version} not found")
            if record.state != LifecycleState.EVALUATED or not record.evaluation:
                raise ValueError("Model must be evaluated before approval")
            thresholds = self._task_thresholds.get(record.task, {"min_precision": 0.80, "min_recall": 0.75, "min_f1": 0.78, "max_ece": 0.10})
            ev = record.evaluation
            if (
                ev.precision < thresholds["min_precision"]
                or ev.recall < thresholds["min_recall"]
                or ev.f1 < thresholds["min_f1"]
                or ev.calibration_error > thresholds["max_ece"]
            ):
                raise ValueError("Model evaluation metrics do not meet minimum task thresholds")
            record.state = LifecycleState.APPROVED
            record.approved_by = reviewer
            record.approved_at = datetime.now(timezone.utc).isoformat()
            record.updated_at = record.approved_at
            self._audit(reviewer, "approve_version", f"{model_id}:{version}", {"role": reviewer_role})
            return asdict(record)

    def configure_rollout(
        self,
        *,
        model_id: str,
        version: str,
        canary_percent: int,
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if actor_role not in {"supervisor", "ml_reviewer", "admin"}:
            raise PermissionError("Actor lacks authorization to configure rollout")
        if not 0 <= canary_percent <= 100:
            raise ValueError("canary_percent must be between 0 and 100")
        with self._lock:
            record = self._versions.get((model_id, version))
            if not record:
                raise KeyError(f"Model {model_id}:{version} not found")
            if record.state not in {LifecycleState.APPROVED, LifecycleState.CANARY, LifecycleState.ACTIVE}:
                raise ValueError("Only approved, canary, or active models can be rolled out")
            if canary_percent == 100:
                for other in self._versions.values():
                    if other.task == record.task and other.version != version and other.state == LifecycleState.ACTIVE:
                        other.state = LifecycleState.DEPRECATED
                        other.canary_percent = 0
                record.state = LifecycleState.ACTIVE
            elif canary_percent > 0:
                record.state = LifecycleState.CANARY
            else:
                record.state = LifecycleState.APPROVED
            record.canary_percent = canary_percent
            record.updated_at = datetime.now(timezone.utc).isoformat()
            self._audit(actor, "configure_rollout", f"{model_id}:{version}", {"canary_percent": canary_percent})
            return asdict(record)

    def route_model_for_subject(self, *, task: str, subject_id: str) -> dict[str, Any]:
        with self._lock:
            candidates = [v for v in self._versions.values() if v.task == task]
            canary = next((v for v in candidates if v.state == LifecycleState.CANARY and v.canary_percent > 0), None)
            active = next((v for v in candidates if v.state == LifecycleState.ACTIVE), None)
            if canary:
                bucket = int(hashlib.sha256(subject_id.encode("utf-8")).hexdigest()[:8], 16) % 100
                if bucket < canary.canary_percent:
                    return {"model_id": canary.model_id, "version": canary.version, "cohort": "canary", "bucket": bucket}
            if active:
                return {"model_id": active.model_id, "version": active.version, "cohort": "stable", "bucket": None}
            raise LookupError(f"No active or canary model available for task '{task}'")

    def log_prediction(
        self,
        *,
        model_id: str,
        version: str,
        task: str,
        score: float,
        reason_code: str,
    ) -> dict[str, Any]:
        if not 0.0 <= score <= 1.0:
            raise ValueError("score must be between 0.0 and 1.0")
        entry = PredictionTelemetry(
            prediction_id=f"PRED-{uuid.uuid4().hex[:12].upper()}",
            model_id=model_id,
            version=version,
            task=task,
            score=score,
            reason_code=reason_code,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._telemetry.append(entry)
            return asdict(entry)

    def ingest_delayed_label(self, *, prediction_id: str, verified_label: int) -> dict[str, Any]:
        if verified_label not in {0, 1}:
            raise ValueError("verified_label must be 0 or 1")
        with self._lock:
            for item in self._telemetry:
                if item.prediction_id == prediction_id:
                    item.verified_label = verified_label
                    return asdict(item)
            raise KeyError(f"Prediction {prediction_id} not found")

    def evaluate_drift_and_quality(self, *, task: str, model_id: str, version: str) -> dict[str, Any]:
        with self._lock:
            samples = [t for t in self._telemetry if t.task == task and t.model_id == model_id and t.version == version]
            if len(samples) < self._min_window_samples:
                return {
                    "status": "insufficient_samples",
                    "sample_size": len(samples),
                    "min_required": self._min_window_samples,
                    "alerts": [],
                }
            avg_score = sum(s.score for s in samples) / len(samples)
            labeled = [s for s in samples if s.verified_label is not None]
            alerts: list[DriftAlert] = []
            if avg_score > 0.78:
                alert = DriftAlert(
                    alert_id=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                    task=task,
                    model_id=model_id,
                    version=version,
                    severity="warning",
                    metric="prediction_mean_score",
                    threshold=0.78,
                    observed_value=round(avg_score, 4),
                    sample_size=len(samples),
                    message="Prediction distribution shifted upward; human review recommended.",
                )
                alerts.append(alert)
                self._alerts.append(alert)
            if len(labeled) >= self._min_window_samples:
                tp = sum(1 for s in labeled if s.score >= 0.5 and s.verified_label == 1)
                fp = sum(1 for s in labeled if s.score >= 0.5 and s.verified_label == 0)
                precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
                if precision < 0.75:
                    alert = DriftAlert(
                        alert_id=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                        task=task,
                        model_id=model_id,
                        version=version,
                        severity="degradation",
                        metric="rolling_precision",
                        threshold=0.75,
                        observed_value=round(precision, 4),
                        sample_size=len(labeled),
                        message="Confirmed quality degradation below precision threshold.",
                    )
                    alerts.append(alert)
                    self._alerts.append(alert)
            return {
                "status": "evaluated",
                "sample_size": len(samples),
                "labeled_size": len(labeled),
                "avg_score": round(avg_score, 4),
                "alerts": [asdict(a) for a in alerts],
            }

    def rollback(self, *, task: str, operator: str, operator_role: str, reason: str) -> dict[str, Any]:
        if operator_role not in {"supervisor", "ml_reviewer", "admin"}:
            raise PermissionError("Operator lacks authorization to rollback")
        if not reason or not reason.strip():
            raise ValueError("Rollback reason is required")
        with self._lock:
            task_versions = [v for v in self._versions.values() if v.task == task]
            for v in task_versions:
                if v.state in {LifecycleState.CANARY, LifecycleState.ACTIVE}:
                    v.state = LifecycleState.ROLLED_BACK
                    v.canary_percent = 0
                    v.updated_at = datetime.now(timezone.utc).isoformat()
            previous = next(
                (v for v in reversed(task_versions) if v.state in {LifecycleState.DEPRECATED, LifecycleState.APPROVED}),
                None,
            )
            if not previous:
                raise LookupError(f"No previous approved/stable version available to restore for task '{task}'")
            previous.state = LifecycleState.ACTIVE
            previous.canary_percent = 100
            previous.updated_at = datetime.now(timezone.utc).isoformat()
            self._audit(operator, "rollback", f"{previous.model_id}:{previous.version}", {"task": task, "reason": reason.strip()})
            return {"restored": asdict(previous), "reason": reason.strip()}

    def list_versions(self, task: Optional[str] = None) -> list[dict[str, Any]]:
        with self._lock:
            items = [v for v in self._versions.values() if task is None or v.task == task]
            return [asdict(v) for v in items]

    def list_audit_log(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._audit_log)


model_lifecycle_service = ModelLifecycleService()
