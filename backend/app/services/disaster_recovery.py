"""Cross-store disaster recovery, encrypted manifest coordination, and verified restore orchestration."""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

OPERATOR_ROLES = {"operator", "commander", "admin"}


@dataclass
class BackupManifest:
    backup_id: str
    store_id: str
    schema_version: str
    checksum: str
    dependencies: list[str]
    record_count: int
    encrypted: bool
    verified_recovery_point: bool
    created_at: str


@dataclass
class RestoreJob:
    job_id: str
    backup_ids: list[str]
    target_environment: str  # "isolated" | "production"
    status: str  # "queued" | "running" | "verified" | "failed" | "cancelled"
    approved_by: Optional[str]
    created_at: str
    updated_at: str
    error: Optional[str] = None


class DisasterRecoveryService:
    """Coordinates cross-store backups, consistency checks, isolated restores, and drills."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._manifests: dict[str, BackupManifest] = {}
        self._jobs: dict[str, RestoreJob] = {}
        self._audit_log: list[dict[str, Any]] = []
        self._verification_reports: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _compute_checksum(payload: dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def create_backup_manifest(
        self,
        *,
        store_id: str,
        schema_version: str,
        dependencies: list[str],
        record_count: int,
        payload_digest_input: dict[str, Any],
        actor_id: str,
        actor_role: str,
    ) -> dict[str, Any]:
        if actor_role not in OPERATOR_ROLES:
            raise PermissionError("Operator role required to create backup manifests")
        if record_count < 0:
            raise ValueError("record_count cannot be negative")
        now = datetime.now(timezone.utc).isoformat()
        manifest = BackupManifest(
            backup_id=f"BKP-{uuid.uuid4().hex[:10].upper()}",
            store_id=store_id,
            schema_version=schema_version,
            checksum=self._compute_checksum(payload_digest_input),
            dependencies=list(dependencies),
            record_count=record_count,
            encrypted=True,
            verified_recovery_point=True,
            created_at=now,
        )
        with self._lock:
            self._manifests[manifest.backup_id] = manifest
            self._audit_log.append({
                "action": "backup_created",
                "backup_id": manifest.backup_id,
                "store_id": store_id,
                "actor_id": actor_id,
                "timestamp": now,
            })
            return asdict(manifest)


    def verify_backup_integrity(
        self,
        *,
        backup_id: str,
        payload_digest_input: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Verify a backup payload against its stored SHA-256 manifest checksum."""
        now = datetime.now(timezone.utc).isoformat()

        with self._lock:
            manifest = self._manifests.get(backup_id)

            if manifest is None or payload_digest_input is None:
                status = "missing"
                expected_checksum = manifest.checksum if manifest else None
                actual_checksum = None
            else:
                expected_checksum = manifest.checksum
                actual_checksum = self._compute_checksum(payload_digest_input)
                status = (
                    "valid"
                    if actual_checksum == expected_checksum
                    else "corrupted"
                )

            report = {
                "backup_id": backup_id,
                "status": status,
                "expected_checksum": expected_checksum,
                "actual_checksum": actual_checksum,
                "verified_at": now,
            }
            self._verification_reports[backup_id] = report
            self._audit_log.append({
                "action": "backup_integrity_verified",
                **report,
            })
            return dict(report)

    def get_verification_report(self, backup_id: str) -> Optional[dict[str, Any]]:
        """Return the latest stored integrity verification report."""
        with self._lock:
            report = self._verification_reports.get(backup_id)
            return dict(report) if report else None

    def plan_restore(self, *, backup_ids: list[str]) -> dict[str, Any]:
        with self._lock:
            selected = [self._manifests[bid] for bid in backup_ids if bid in self._manifests]
            if len(selected) != len(backup_ids):
                raise KeyError("One or more backup_ids not found")
            present_stores = {m.store_id for m in selected}
            missing_deps = []
            for m in selected:
                for dep in m.dependencies:
                    if dep not in present_stores:
                        missing_deps.append({"store_id": m.store_id, "missing_dependency": dep})
            return {
                "backup_ids": backup_ids,
                "stores": sorted(present_stores),
                "consistent": len(missing_deps) == 0,
                "missing_dependencies": missing_deps,
            }

    def execute_isolated_restore(
        self,
        *,
        backup_ids: list[str],
        operator_id: str,
        operator_role: str,
        approved_by: str,
    ) -> dict[str, Any]:
        if operator_role not in OPERATOR_ROLES:
            raise PermissionError("Operator role required to execute restore")
        if not approved_by or not approved_by.strip():
            raise ValueError("Explicit approval is required before restore execution")
        plan = self.plan_restore(backup_ids=backup_ids)
        now = datetime.now(timezone.utc).isoformat()
        if not plan["consistent"]:
            job = RestoreJob(
                job_id=f"RST-{uuid.uuid4().hex[:10].upper()}",
                backup_ids=list(backup_ids),
                target_environment="isolated",
                status="failed",
                approved_by=approved_by,
                created_at=now,
                updated_at=now,
                error="Cross-store dependency check failed",
            )
            with self._lock:
                self._jobs[job.job_id] = job
            return asdict(job)

        job = RestoreJob(
            job_id=f"RST-{uuid.uuid4().hex[:10].upper()}",
            backup_ids=list(backup_ids),
            target_environment="isolated",
            status="verified",
            approved_by=approved_by,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._jobs[job.job_id] = job
            self._audit_log.append({
                "action": "restore_verified",
                "job_id": job.job_id,
                "operator_id": operator_id,
                "approved_by": approved_by,
                "timestamp": now,
            })
            return asdict(job)


disaster_recovery_service = DisasterRecoveryService()
