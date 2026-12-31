"""Durability and lease-claiming tests for NotificationDeliveryService."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from app.services.notification_delivery import NotificationDeliveryService
from app.services.notification_delivery_models import NotificationDeliveryRow


def test_notification_persistence_and_lease_claiming(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'notif.db'}"
    s1 = NotificationDeliveryService(database_url=db_url)
    d1 = s1.record_delivery(
        tenant_id="t1",
        event_ref="INC-99",
        recipient_id="u-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="idem-persist",
    )

    # Restart simulation: idempotency key survives.
    s2 = NotificationDeliveryService(database_url=db_url)
    d2 = s2.record_delivery(
        tenant_id="t1",
        event_ref="INC-99",
        recipient_id="u-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="idem-persist",
    )
    assert d1["delivery_id"] == d2["delivery_id"]

    t0 = datetime.now(timezone.utc)
    assert s2.claim_due_delivery(delivery_id=d1["delivery_id"], worker_id="w1", lease_seconds=10, now=t0) is True
    assert s2.claim_due_delivery(delivery_id=d1["delivery_id"], worker_id="w2", lease_seconds=10, now=t0 + timedelta(seconds=5)) is False
    # After lease expires, w2 recovers cleanly.
    assert s2.claim_due_delivery(delivery_id=d1["delivery_id"], worker_id="w2", lease_seconds=10, now=t0 + timedelta(seconds=15)) is True


def test_processing_delivery_with_missing_lease_is_not_reclaimed_as_expired(tmp_path):
    from sqlalchemy import update

    db_url = f"sqlite:///{tmp_path / 'missing-lease.db'}"
    svc = NotificationDeliveryService(database_url=db_url)

    delivery = svc.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-100",
        recipient_id="user-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="missing-lease-test",
    )

    now = datetime.now(timezone.utc)

    assert svc.claim_due_delivery(
        delivery_id=delivery["delivery_id"],
        worker_id="worker-1",
        lease_seconds=30,
        now=now,
    ) is True

    # Simulate legacy or incomplete processing data with no lease expiry.
    with svc._open_session() as session:
        session.execute(
            update(NotificationDeliveryRow)
            .where(NotificationDeliveryRow.delivery_id == delivery["delivery_id"])
            .values(lease_expires_at=None)
        )
        session.commit()

    # A missing expiry is unknown, not proof that the original worker stopped.
    assert svc.claim_due_delivery(
        delivery_id=delivery["delivery_id"],
        worker_id="worker-2",
        lease_seconds=30,
        now=now + timedelta(seconds=1),
    ) is False

    with svc._open_session() as session:
        row = session.get(NotificationDeliveryRow, delivery["delivery_id"])
        assert row.status == "processing"
        assert row.lease_owner == "worker-1"
        assert row.lease_expires_at is None
    diagnostics = svc.list_processing_leases(
        tenant_id="tenant-a",
        now=now + timedelta(seconds=1),
    )
    assert diagnostics[0]["lease_state"] == "unknown"


def test_processing_lease_diagnostics_classify_boundary_and_scope_by_tenant(tmp_path):
    svc = NotificationDeliveryService(database_url=f"sqlite:///{tmp_path / 'lease-diagnostics.db'}")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    expired = svc.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-101",
        recipient_id="user-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="expired-lease",
    )
    active = svc.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-102",
        recipient_id="user-2",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="active-lease",
    )
    other_tenant = svc.record_delivery(
        tenant_id="tenant-b",
        event_ref="INC-103",
        recipient_id="user-3",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="other-tenant-lease",
    )

    assert svc.claim_due_delivery(
        delivery_id=expired["delivery_id"],
        worker_id="worker-expired",
        lease_seconds=10,
        now=now,
    )
    assert svc.claim_due_delivery(
        delivery_id=active["delivery_id"],
        worker_id="worker-active",
        lease_seconds=30,
        now=now,
    )
    assert svc.claim_due_delivery(
        delivery_id=other_tenant["delivery_id"],
        worker_id="worker-other",
        lease_seconds=5,
        now=now,
    )

    diagnostics = svc.list_processing_leases(
        tenant_id="tenant-a",
        limit=100,
        now=now + timedelta(seconds=10),
    )
    by_id = {lease["delivery_id"]: lease for lease in diagnostics}

    assert by_id[expired["delivery_id"]]["lease_state"] == "expired"
    assert by_id[active["delivery_id"]]["lease_state"] == "active"
    assert other_tenant["delivery_id"] not in by_id
    assert len(svc.list_processing_leases(tenant_id="tenant-a", limit=1, now=now)) == 1
    with pytest.raises(ValueError, match="between 1 and 100"):
        svc.list_processing_leases(tenant_id="tenant-a", limit=101, now=now)


def test_expired_lease_recovery_is_audited_and_safe_to_repeat(tmp_path):
    svc = NotificationDeliveryService(database_url=f"sqlite:///{tmp_path / 'lease-recovery.db'}")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    recovered_at = now + timedelta(seconds=10)
    delivery = svc.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-104",
        recipient_id="user-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="recover-expired-lease",
    )
    assert svc.claim_due_delivery(
        delivery_id=delivery["delivery_id"],
        worker_id="worker-1",
        lease_seconds=10,
        now=now,
    )

    result = svc.recover_expired_lease(
        delivery_id=delivery["delivery_id"],
        tenant_id="tenant-a",
        actor_id="admin-1",
        reason="Worker stopped responding",
        now=recovered_at,
    )
    assert result["recovered"] is True
    assert result["delivery"]["status"] == "queued"
    assert result["audit"]["actor_id"] == "admin-1"
    assert result["audit"]["reason"] == "Worker stopped responding"
    assert result["audit"]["previous_status"] == "processing"
    assert result["audit"]["new_status"] == "queued"

    repeated = svc.recover_expired_lease(
        delivery_id=delivery["delivery_id"],
        tenant_id="tenant-a",
        actor_id="admin-1",
        reason="Worker stopped responding",
        now=recovered_at + timedelta(seconds=1),
    )
    assert repeated == {
        "recovered": False,
        "delivery_id": delivery["delivery_id"],
        "status": "queued",
        "reason": "not_processing",
    }
    assert svc.list_lease_recovery_audit(tenant_id="tenant-a") == [
        {
            "audit_id": result["audit"]["audit_id"],
            "delivery_id": delivery["delivery_id"],
            "actor_id": "admin-1",
            "reason": "Worker stopped responding",
            "previous_status": "processing",
            "new_status": "queued",
            "created_at": recovered_at.isoformat(),
        }
    ]


def test_live_lease_cannot_be_recovered(tmp_path):
    svc = NotificationDeliveryService(database_url=f"sqlite:///{tmp_path / 'live-lease.db'}")
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    delivery = svc.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-105",
        recipient_id="user-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="live-lease",
    )
    assert svc.claim_due_delivery(
        delivery_id=delivery["delivery_id"],
        worker_id="worker-live",
        lease_seconds=10,
        now=now,
    )

    result = svc.recover_expired_lease(
        delivery_id=delivery["delivery_id"],
        tenant_id="tenant-a",
        actor_id="admin-1",
        reason="Check active attempt",
        now=now + timedelta(seconds=9),
    )

    assert result["recovered"] is False
    assert result["reason"] == "lease_active"
    with svc._open_session() as session:
        row = session.get(NotificationDeliveryRow, delivery["delivery_id"])
        assert row.status == "processing"
        assert row.lease_owner == "worker-live"
        assert row.lease_expires_at is not None
    assert svc.list_lease_recovery_audit(tenant_id="tenant-a") == []


def test_channel_preferences_stay_fresh_across_service_instances(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'shared-preferences.db'}"
    settings_worker = NotificationDeliveryService(database_url=db_url)
    delivery_worker = NotificationDeliveryService(database_url=db_url)

    disabled_delivery = settings_worker.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-DISABLED",
        recipient_id="user-a",
        channel="sms",
        status="failed",
        provider_code="TIMEOUT",
        idempotency_key="preference-disabled",
    )
    settings_worker.set_channel_preference(
        recipient_id="user-a",
        channel="sms",
        enabled=False,
    )
    cancelled = delivery_worker.retry_delivery(
        delivery_id=disabled_delivery["delivery_id"],
        tenant_id="tenant-a",
        actor_id="user-a",
        reason="Retry after preference change",
    )
    assert cancelled["status"] == "cancelled"

    enabled_delivery = settings_worker.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-ENABLED",
        recipient_id="user-a",
        channel="sms",
        status="failed",
        provider_code="TIMEOUT",
        idempotency_key="preference-enabled",
    )
    settings_worker.set_channel_preference(
        recipient_id="user-a",
        channel="sms",
        enabled=True,
    )
    queued = delivery_worker.retry_delivery(
        delivery_id=enabled_delivery["delivery_id"],
        tenant_id="tenant-a",
        actor_id="user-a",
        reason="Retry after preference change",
    )
    assert queued["status"] == "queued"


def test_concurrent_workers_cannot_claim_the_same_queued_delivery(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'concurrent-claims.db'}"
    seed_service = NotificationDeliveryService(database_url=db_url)
    delivery = seed_service.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-106",
        recipient_id="user-1",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="concurrent-claim",
    )
    services = [
        NotificationDeliveryService(database_url=db_url),
        NotificationDeliveryService(database_url=db_url),
    ]
    barrier = Barrier(2)

    def claim(service, worker_id):
        barrier.wait()
        return service.claim_due_delivery(
            delivery_id=delivery["delivery_id"],
            worker_id=worker_id,
            lease_seconds=30,
            now=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(
            lambda args: claim(*args),
            [(services[0], "worker-1"), (services[1], "worker-2")],
        ))

    assert sum(results) == 1