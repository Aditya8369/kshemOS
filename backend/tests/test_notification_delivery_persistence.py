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
