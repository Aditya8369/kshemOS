import pytest

from app.services.tenant_workload import QuotaPolicy, TenantWorkloadManager


def test_tenant_concurrency_limit_and_isolation():
    manager = TenantWorkloadManager(QuotaPolicy(concurrent_jobs=1))
    first = manager.admit("tenant-a", idempotency_key="a1")
    second = manager.admit("tenant-a", idempotency_key="a2")
    other = manager.admit("tenant-b", idempotency_key="b1")

    assert first.outcome == "allow"
    assert second.outcome == "defer"
    assert other.outcome == "allow"


def test_idempotency_does_not_consume_quota_twice():
    manager = TenantWorkloadManager()
    first = manager.admit("tenant-a", idempotency_key="same")
    repeated = manager.admit("tenant-a", idempotency_key="same")

    assert first == repeated
    assert manager.usage("tenant-a")["requests_in_window"] == 1


def test_client_cannot_select_another_tenant():
    manager = TenantWorkloadManager()
    manager.admit("authenticated-tenant", idempotency_key="job-1")

    assert manager.usage("authenticated-tenant")["active_jobs"] == 1
    assert manager.usage("attacker-tenant")["active_jobs"] == 0


def test_fair_scheduler_prevents_tenant_starvation():
    manager = TenantWorkloadManager(QuotaPolicy(concurrent_jobs=1))
    manager.GLOBAL_MAX_ACTIVE = 1

    first = manager.admit("tenant-a", idempotency_key="a1")
    queued_a = manager.admit("tenant-a", idempotency_key="a2")
    queued_b = manager.admit("tenant-b", idempotency_key="b1")

    assert first.outcome == "allow"
    assert queued_a.outcome == "defer"
    assert queued_b.outcome == "defer"

    result_a = manager.complete("tenant-a", first.job_id)
    assert result_a["promoted"]["tenant_id"] == "tenant-a"

    result_b = manager.complete("tenant-a", queued_a.job_id)
    assert result_b["promoted"]["tenant_id"] == "tenant-b"


def test_critical_queue_promotes_after_completion():
    manager = TenantWorkloadManager()
    manager.CRITICAL_MAX_ACTIVE = 1

    first = manager.admit(
        "tenant-a", workload="critical", idempotency_key="c1"
    )
    second = manager.admit(
        "tenant-b", workload="critical", idempotency_key="c2"
    )

    result = manager.complete("tenant-a", first.job_id)

    assert result["completed"] is True
    assert result["promoted"]["tenant_id"] == "tenant-b"
    assert result["promoted"]["job_id"] == second.job_id


def test_global_limits_are_independent_of_tenant_policy():
    manager = TenantWorkloadManager(
        QuotaPolicy(concurrent_jobs=200, queued_jobs=500)
    )
    manager.GLOBAL_MAX_ACTIVE = 1

    first = manager.admit("tenant-a", idempotency_key="a1")
    second = manager.admit("tenant-b", idempotency_key="b1")

    assert first.outcome == "allow"
    assert second.outcome == "defer"


def test_critical_workload_uses_reserved_capacity():
    manager = TenantWorkloadManager()
    manager.CRITICAL_MAX_ACTIVE = 1

    first = manager.admit(
        "tenant-a", workload="critical", idempotency_key="c1"
    )
    second = manager.admit(
        "tenant-b", workload="critical", idempotency_key="c2"
    )

    assert first.outcome == "allow"
    assert second.outcome == "defer"


def test_completion_releases_capacity():
    manager = TenantWorkloadManager(QuotaPolicy(concurrent_jobs=1))
    first = manager.admit("tenant-a", idempotency_key="a1")
    second = manager.admit("tenant-a", idempotency_key="a2")

    result = manager.complete("tenant-a", first.job_id)

    assert result["completed"] is True
    assert result["promoted"]["job_id"] == second.job_id


def test_invalid_workload_rejected():
    manager = TenantWorkloadManager()
    result = manager.admit(
        "tenant-a", workload="unknown", idempotency_key="x"
    )
    assert result.outcome == "reject"


def test_bounded_queue_rejects_excess_jobs():
    manager = TenantWorkloadManager(QuotaPolicy(concurrent_jobs=1, queued_jobs=1))
    manager.admit("tenant-a", idempotency_key="a1")
    manager.admit("tenant-a", idempotency_key="a2")
    result = manager.admit("tenant-a", idempotency_key="a3")

    assert result.outcome == "reject"

def test_tenant_cannot_complete_another_tenants_critical_job():
    manager = TenantWorkloadManager()

    job = manager.admit(
        "tenant-a", workload="critical", idempotency_key="critical-a"
    )

    result = manager.complete("tenant-b", job.job_id)

    assert result["completed"] is False
    assert result["reason"] == "tenant_mismatch"
    assert manager.operator_status()["critical_active"] == 1

def test_idempotency_updates_when_batch_job_is_promoted():
    manager = TenantWorkloadManager(QuotaPolicy(concurrent_jobs=1))

    first = manager.admit("tenant-a", idempotency_key="batch-1")
    queued = manager.admit("tenant-a", idempotency_key="batch-2")

    manager.complete("tenant-a", first.job_id)

    repeated = manager.admit("tenant-a", idempotency_key="batch-2")
    assert repeated.outcome == "allow"
    assert repeated.job_id == queued.job_id


def test_idempotency_updates_when_critical_job_is_promoted():
    manager = TenantWorkloadManager()
    manager.CRITICAL_MAX_ACTIVE = 1

    first = manager.admit(
        "tenant-a", workload="critical", idempotency_key="critical-1"
    )
    queued = manager.admit(
        "tenant-b", workload="critical", idempotency_key="critical-2"
    )

    manager.complete("tenant-a", first.job_id)

    repeated = manager.admit(
        "tenant-b", workload="critical", idempotency_key="critical-2"
    )
    assert repeated.outcome == "allow"
    assert repeated.job_id == queued.job_id
