"""Tenant-aware workload admission, quotas, and fair bounded scheduling."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QuotaPolicy:
    requests_per_minute: int = 60
    concurrent_jobs: int = 3
    queued_jobs: int = 10


@dataclass(frozen=True)
class AdmissionDecision:
    outcome: str
    reason: str
    retry_after: int = 0
    job_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "reason": self.reason,
            "retry_after": self.retry_after,
            "job_id": self.job_id,
        }


class TenantWorkloadManager:
    """Thread-safe in-process quota manager with tenant round-robin scheduling.

    Critical intake has an independent reserved capacity and never waits
    behind batch analysis jobs.
    """

    GLOBAL_MAX_ACTIVE = 100
    GLOBAL_MAX_QUEUED = 500
    CRITICAL_MAX_ACTIVE = 20
    CRITICAL_MAX_QUEUED = 100

    def __init__(self, policy: QuotaPolicy | None = None, clock=time.monotonic):
        self.policy = policy or QuotaPolicy()
        self.clock = clock
        self._lock = threading.RLock()
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._active: dict[str, set[str]] = defaultdict(set)
        self._queued: dict[str, deque[dict[str, Any]]] = defaultdict(deque)
        self._tenant_order: deque[str] = deque()
        self._idempotency: dict[tuple[str, str], AdmissionDecision] = {}
        self._critical_active: dict[str, str] = {}
        self._critical_queue: deque[dict[str, Any]] = deque()
        self._audit: deque[dict[str, Any]] = deque(maxlen=1000)
        self._next_id = 0

    def _record(self, tenant: str, action: str, reason: str) -> None:
        self._audit.append({
            "tenant_id": tenant,
            "action": action,
            "reason": reason,
            "timestamp": time.time(),
        })

    def admit(
        self,
        tenant_id: str,
        *,
        workload: str = "batch",
        idempotency_key: str,
    ) -> AdmissionDecision:
        if not tenant_id or not tenant_id.strip():
            return AdmissionDecision("reject", "tenant_required")
        if not idempotency_key or len(idempotency_key) > 128:
            return AdmissionDecision("reject", "valid_idempotency_key_required")
        if workload not in {"critical", "batch"}:
            return AdmissionDecision("reject", "unsupported_workload")

        tenant_id = tenant_id.strip()
        key = (tenant_id, idempotency_key)

        with self._lock:
            existing = self._idempotency.get(key)
            if existing is not None:
                return existing

            now = self.clock()
            requests = self._requests[tenant_id]
            while requests and now - requests[0] >= 60:
                requests.popleft()

            if len(requests) >= self.policy.requests_per_minute:
                decision = AdmissionDecision("defer", "tenant_request_rate_limit", 60)
                self._record(tenant_id, "throttled", decision.reason)
                return decision

            requests.append(now)
            self._next_id += 1
            job_id = f"job-{self._next_id:08d}"

            if workload == "critical":
                if len(self._critical_active) < self.CRITICAL_MAX_ACTIVE:
                    self._critical_active[job_id] = tenant_id
                    decision = AdmissionDecision("allow", "critical_capacity_reserved", job_id=job_id)
                elif len(self._critical_queue) < self.CRITICAL_MAX_QUEUED:
                    self._critical_queue.append({
                        "job_id": job_id, "tenant_id": tenant_id,
                    })
                    decision = AdmissionDecision("defer", "critical_queue", job_id=job_id)
                else:
                    decision = AdmissionDecision("reject", "critical_capacity_exhausted")
            else:
                tenant_active = len(self._active[tenant_id])
                tenant_queued = len(self._queued[tenant_id])
                global_active = sum(map(len, self._active.values()))
                global_queued = sum(map(len, self._queued.values()))

                if tenant_active >= self.policy.concurrent_jobs:
                    if tenant_queued >= self.policy.queued_jobs:
                        decision = AdmissionDecision("reject", "tenant_capacity_exhausted")
                    elif global_queued >= self.GLOBAL_MAX_QUEUED:
                        decision = AdmissionDecision("reject", "global_queue_capacity_exhausted")
                    else:
                        self._enqueue(tenant_id, job_id)
                        decision = AdmissionDecision("defer", "tenant_concurrency_limit", job_id=job_id)
                elif global_active >= self.GLOBAL_MAX_ACTIVE:
                    if global_queued >= self.GLOBAL_MAX_QUEUED or tenant_queued >= self.policy.queued_jobs:
                        decision = AdmissionDecision("reject", "global_capacity_exhausted")
                    else:
                        self._enqueue(tenant_id, job_id)
                        decision = AdmissionDecision("defer", "global_capacity_limit", job_id=job_id)
                else:
                    self._active[tenant_id].add(job_id)
                    decision = AdmissionDecision("allow", "capacity_available", job_id=job_id)

            if decision.job_id is not None:
                self._idempotency[key] = decision
            self._record(tenant_id, decision.outcome, decision.reason)
            return decision

    def _mark_promoted(self, job: dict[str, Any]) -> None:
        for key, decision in self._idempotency.items():
            if key[0] == job["tenant_id"] and decision.job_id == job["job_id"]:
                self._idempotency[key] = AdmissionDecision(
                    "allow", "queued_job_promoted", job_id=job["job_id"]
                )
                break

    def _enqueue(self, tenant_id: str, job_id: str) -> None:
        if not self._queued[tenant_id]:
            self._tenant_order.append(tenant_id)
        self._queued[tenant_id].append({"job_id": job_id, "tenant_id": tenant_id})

    def complete(self, tenant_id: str, job_id: str, *, cancelled: bool = False) -> dict[str, Any]:
        """Release active capacity and promote the next fair batch job."""
        with self._lock:
            if job_id in self._critical_active:
                if self._critical_active[job_id] != tenant_id:
                    return {"completed": False, "reason": "tenant_mismatch"}
                del self._critical_active[job_id]
                promoted = None
                if self._critical_queue:
                    promoted = self._critical_queue.popleft()
                    self._critical_active[promoted["job_id"]] = promoted["tenant_id"]
                    self._mark_promoted(promoted)
                self._record(
                    tenant_id,
                    "cancelled" if cancelled else "completed",
                    "critical_capacity_released",
                )
                return {
                    "completed": True,
                    "lane": "critical",
                    "cancelled": cancelled,
                    "promoted": promoted,
                }

            active = self._active.get(tenant_id)
            if not active or job_id not in active:
                return {"completed": False, "reason": "job_not_active"}

            active.remove(job_id)
            promoted = self._promote_one()
            self._record(tenant_id, "cancelled" if cancelled else "completed", "capacity_released")
            return {"completed": True, "promoted": promoted, "cancelled": cancelled}

    def _promote_one(self) -> dict[str, Any] | None:
        while self._tenant_order:
            tenant = self._tenant_order.popleft()
            queue = self._queued[tenant]
            if not queue:
                continue
            job = queue.popleft()
            self._active[tenant].add(job["job_id"])
            self._mark_promoted(job)
            if queue:
                self._tenant_order.append(tenant)
            return job
        return None

    def usage(self, tenant_id: str) -> dict[str, Any]:
        with self._lock:
            now = self.clock()
            requests = self._requests[tenant_id]
            while requests and now - requests[0] >= 60:
                requests.popleft()
            return {
                "tenant_id": tenant_id,
                "requests_in_window": len(requests),
                "request_limit": self.policy.requests_per_minute,
                "active_jobs": len(self._active[tenant_id]),
                "concurrent_job_limit": self.policy.concurrent_jobs,
                "queued_jobs": len(self._queued[tenant_id]),
                "queue_limit": self.policy.queued_jobs,
                "reset_in_seconds": max(0, int(60 - (now - requests[0]))) if requests else 0,
            }

    def operator_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "batch_active": sum(map(len, self._active.values())),
                "batch_queued": sum(map(len, self._queued.values())),
                "critical_active": len(self._critical_active),
                "critical_queued": len(self._critical_queue),
                "global_active_limit": self.GLOBAL_MAX_ACTIVE,
                "global_queue_limit": self.GLOBAL_MAX_QUEUED,
                "audit_events": list(self._audit),
            }


workload_manager = TenantWorkloadManager()
