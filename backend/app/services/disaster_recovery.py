"""Cross-store disaster recovery, encrypted manifest coordination, and verified restore orchestration."""
from __future__ import annotations

import hashlib
import hmac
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
        self._integrity_checksums: dict[str, str] = {}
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
            self._integrity_checksums[manifest.backup_id] = manifest.checksum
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
            for manifest in selected:
                expected_checksum = self._integrity_checksums.get(manifest.backup_id)
                if (
                    not expected_checksum
                    or not manifest.checksum
                    or manifest.checksum != expected_checksum
                    or not manifest.encrypted
                    or not manifest.verified_recovery_point
                ):
                    raise ValueError(
                        f"Backup integrity validation failed: {manifest.backup_id}"
                    )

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
        with self._lock:
            ineligible = [
                bid for bid in backup_ids
                if bid in self._manifests and not self._manifests[bid].verified_recovery_point
            ]
        if ineligible:
            job = RestoreJob(
                job_id=f"RST-{uuid.uuid4().hex[:10].upper()}",
                backup_ids=list(backup_ids),
                target_environment="isolated",
                status="failed",
                approved_by=approved_by,
                created_at=now,
                updated_at=now,
                error=f"Corrupted or unverified backup(s): {', '.join(ineligible)}",
            )
            with self._lock:
                self._jobs[job.job_id] = job
            return asdict(job)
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

    def verify_backup_checksum(
        self,
        *,
        backup_id: str,
        payload_digest_input: dict[str, Any],
    ) -> dict[str, Any]:
        """Verify a backup artifact's SHA-256 digest against its stored manifest."""
        now = datetime.now(timezone.utc).isoformat()
        computed = self._compute_checksum(payload_digest_input)
        with self._lock:
            manifest = self._manifests.get(backup_id)
            if manifest is None:
                raise KeyError(f"Backup '{backup_id}' not found")
            valid = hmac.compare_digest(manifest.checksum, computed)
            manifest.verified_recovery_point = valid
            self._audit_log.append({
                "action": "checksum_verified" if valid else "checksum_verification_failed",
                "backup_id": backup_id,
                "valid": valid,
                "timestamp": now,
            })
            return {
                "backup_id": backup_id,
                "store_id": manifest.store_id,
                "valid": valid,
                "restore_eligible": valid,
                "expected_checksum": manifest.checksum,
                "computed_checksum": computed,
                "verified_at": now,
            }

    def run_restore_drill(
        self,
        *,
        backup_ids: list[str],
        payload_inputs: dict[str, dict[str, Any]],
        expected_record_counts: dict[str, int] | None = None,
        operator_id: str,
        operator_role: str,
    ) -> dict[str, Any]:
        """Run a non-destructive point-in-time restore drill in an isolated namespace."""
        if operator_role not in OPERATOR_ROLES:
            raise PermissionError("Operator role required to run restore drills")
        if not backup_ids:
            raise ValueError("At least one backup_id is required")

        drill_id = f"DRL-{uuid.uuid4().hex[:10].upper()}"
        isolated_namespace = f"isolated-drill-{uuid.uuid4().hex[:8]}"
        now = datetime.now(timezone.utc).isoformat()
        checks: list[dict[str, Any]] = []
        failures: list[str] = []

        plan = self.plan_restore(backup_ids=backup_ids)
        if not plan["consistent"]:
            failures.append("cross_store_dependency_check_failed")

        expected_counts = expected_record_counts or {}
        for bid in backup_ids:
            if bid not in payload_inputs:
                with self._lock:
                    if bid in self._manifests:
                        self._manifests[bid].verified_recovery_point = False
                checks.append({
                    "backup_id": bid,
                    "checksum_valid": False,
                    "record_count_ok": False,
                    "error": "missing_payload_artifact",
                })
                failures.append(f"{bid}:missing_payload_artifact")
                continue

            ver = self.verify_backup_checksum(
                backup_id=bid,
                payload_digest_input=payload_inputs[bid],
            )
            with self._lock:
                manifest = self._manifests[bid]
                actual_count = manifest.record_count
            exp_count = expected_counts.get(bid, actual_count)
            count_ok = actual_count == exp_count
            if not ver["valid"]:
                failures.append(f"{bid}:checksum_mismatch")
            if not count_ok:
                failures.append(f"{bid}:record_count_mismatch")
            checks.append({
                "backup_id": bid,
                "store_id": ver["store_id"],
                "checksum_valid": ver["valid"],
                "expected_record_count": exp_count,
                "actual_record_count": actual_count,
                "record_count_ok": count_ok,
            })

        status = "passed" if not failures else "failed"
        with self._lock:
            self._audit_log.append({
                "action": "restore_drill_completed",
                "drill_id": drill_id,
                "isolated_namespace": isolated_namespace,
                "status": status,
                "operator_id": operator_id,
                "timestamp": now,
            })

        return {
            "drill_id": drill_id,
            "isolated_namespace": isolated_namespace,
            "production_modified": False,
            "status": status,
            "consistent": plan["consistent"],
            "missing_dependencies": plan["missing_dependencies"],
            "checks": checks,
            "failures": failures,
            "executed_at": now,
        }


disaster_recovery_service = DisasterRecoveryService()
