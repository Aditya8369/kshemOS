"""Durability and lease-claiming tests for NotificationDeliveryService."""

from datetime import datetime, timedelta, timezone

from app.services.notification_delivery import NotificationDeliveryService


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


def test_processing_delivery_with_missing_lease_can_be_reclaimed(tmp_path):
    from sqlalchemy import update

    from app.services.notification_delivery_models import NotificationDeliveryRow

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

    # A second worker should be able to recover the missing lease.
    assert svc.claim_due_delivery(
        delivery_id=delivery["delivery_id"],
        worker_id="worker-2",
        lease_seconds=30,
        now=now + timedelta(seconds=1),
    ) is True

    with svc._open_session() as session:
        row = session.get(NotificationDeliveryRow, delivery["delivery_id"])
        assert row.status == "processing"
        assert row.lease_owner == "worker-2"
        assert row.lease_expires_at is not None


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
