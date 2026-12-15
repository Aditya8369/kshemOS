"""Safe detection rule dry-run preview and before/after impact comparison service."""
from __future__ import annotations

import re
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

MAX_SAMPLE_SIZE = 200
ALLOWED_PREVIEW_ROLES = {"rule_author", "supervisor", "admin"}


@dataclass
class PreviewComparisonRecord:
    sample_id: str
    severity: str
    baseline_matched: bool
    draft_matched: bool
    delta: str  # "newly_matched" | "no_longer_matched" | "unchanged_matched" | "unchanged_unmatched"
    reason_codes: list[str]


@dataclass
class DryRunPreviewResult:
    preview_id: str
    rule_id: str
    baseline_version: str
    draft_version: str
    evaluator_version: str
    status: str  # "completed" | "cancelled"
    sample_size: int
    baseline_matched_count: int
    draft_matched_count: int
    newly_matched_count: int
    no_longer_matched_count: int
    unchanged_count: int
    records: list[PreviewComparisonRecord]
    created_by: str
    created_at: str


class RuleDryRunService:
    """Evaluates draft detection rules against bounded samples without production side effects."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._previews: dict[str, DryRunPreviewResult] = {}
        self._audit_log: list[dict[str, Any]] = []

    @staticmethod
    def _validate_rule_spec(rule_spec: dict[str, Any]) -> list[str]:
        keywords = rule_spec.get("keywords")
        if not isinstance(keywords, list) or not keywords:
            raise ValueError("rule_spec.keywords must be a non-empty list")
        cleaned = [str(k).strip().lower() for k in keywords if str(k).strip()]
        if not cleaned:
            raise ValueError("rule_spec.keywords must contain at least one non-empty keyword")
        return cleaned

    @staticmethod
    def _evaluate_sample(keywords: list[str], text: str) -> tuple[bool, list[str]]:
        lowered = (text or "").lower()
        reasons = [f"kw:{kw}" for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", lowered)]
        return (len(reasons) > 0, reasons)

    def run_preview(
        self,
        *,
        rule_id: str,
        baseline_version: str,
        draft_version: str,
        baseline_spec: dict[str, Any],
        draft_spec: dict[str, Any],
        samples: list[dict[str, Any]],
        actor: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if actor_role not in ALLOWED_PREVIEW_ROLES:
            raise PermissionError("Actor lacks permission to run rule dry-run previews")
        if len(samples) > MAX_SAMPLE_SIZE:
            raise ValueError(f"Sample size exceeds maximum limit of {MAX_SAMPLE_SIZE}")
        baseline_kw = self._validate_rule_spec(baseline_spec)
        draft_kw = self._validate_rule_spec(draft_spec)

        records: list[PreviewComparisonRecord] = []
        base_count = 0
        draft_count = 0
        newly = 0
        no_longer = 0
        unchanged = 0

        for idx, sample in enumerate(samples):
            sample_id = str(sample.get("sample_id") or f"SMP-{idx + 1}")
            severity = str(sample.get("severity") or "medium")
            text = str(sample.get("text") or "")
            b_hit, _ = self._evaluate_sample(baseline_kw, text)
            d_hit, d_reasons = self._evaluate_sample(draft_kw, text)
            if b_hit:
                base_count += 1
            if d_hit:
                draft_count += 1
            if not b_hit and d_hit:
                delta = "newly_matched"
                newly += 1
            elif b_hit and not d_hit:
                delta = "no_longer_matched"
                no_longer += 1
            elif b_hit and d_hit:
                delta = "unchanged_matched"
                unchanged += 1
            else:
                delta = "unchanged_unmatched"
                unchanged += 1
            records.append(
                PreviewComparisonRecord(
                    sample_id=sample_id,
                    severity=severity,
                    baseline_matched=b_hit,
                    draft_matched=d_hit,
                    delta=delta,
                    reason_codes=d_reasons,
                )
            )

        preview = DryRunPreviewResult(
            preview_id=f"PRV-{uuid.uuid4().hex[:10].upper()}",
            rule_id=rule_id,
            baseline_version=baseline_version,
            draft_version=draft_version,
            evaluator_version="1.0.0",
            status="completed",
            sample_size=len(samples),
            baseline_matched_count=base_count,
            draft_matched_count=draft_count,
            newly_matched_count=newly,
            no_longer_matched_count=no_longer,
            unchanged_count=unchanged,
            records=records,
            created_by=actor,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._previews[preview.preview_id] = preview
            self._audit_log.append({
                "event": "preview_completed",
                "preview_id": preview.preview_id,
                "rule_id": rule_id,
                "actor": actor,
                "timestamp": preview.created_at,
            })
            return asdict(preview)

    def cancel_preview(self, *, preview_id: str, actor: str) -> dict[str, Any]:
        with self._lock:
            preview = self._previews.get(preview_id)
            if not preview:
                raise KeyError("Preview not found")
            preview.status = "cancelled"
            self._audit_log.append({
                "event": "preview_cancelled",
                "preview_id": preview_id,
                "actor": actor,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return asdict(preview)

    def get_preview(self, *, preview_id: str, severity: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            preview = self._previews.get(preview_id)
            if not preview:
                raise KeyError("Preview not found")
            data = asdict(preview)
            if severity:
                data["records"] = [r for r in data["records"] if r["severity"] == severity]
            return data


rule_dry_run_service = RuleDryRunService()
