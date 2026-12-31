from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.notification_delivery import NotificationDeliveryService


def test_delivery_idempotency_and_preference_respect_on_retry():
    svc = NotificationDeliveryService()
    d1 = svc.record_delivery(
        tenant_id="t1",
        event_ref="INC-1",
        recipient_id="u1",
        channel="sms",
        status="failed",
        provider_code="TIMEOUT",
        idempotency_key="k1",
    )
    d2 = svc.record_delivery(
        tenant_id="t1",
        event_ref="INC-1",
        recipient_id="u1",
        channel="sms",
        status="failed",
        provider_code="TIMEOUT",
        idempotency_key="k1",
    )
    assert d1["delivery_id"] == d2["delivery_id"]
    svc.set_channel_preference(recipient_id="u1", channel="sms", enabled=False)
    retried = svc.retry_delivery(delivery_id=d1["delivery_id"], tenant_id="t1", actor_id="u1", reason="Retry")
    assert retried["status"] == "cancelled"
from app.services.notification_delivery import NotificationDeliveryService
import pytest


def test_idempotency_is_tenant_scoped():
    svc = NotificationDeliveryService()
    first = svc.record_delivery(
        tenant_id="tenant-a", event_ref="INC-1",
        recipient_id="u1", channel="email", status="queued",
        provider_code="", idempotency_key="same-key",
    )
    second = svc.record_delivery(
        tenant_id="tenant-b", event_ref="INC-1",
        recipient_id="u1", channel="email", status="queued",
        provider_code="", idempotency_key="same-key",
    )
    assert first["delivery_id"] != second["delivery_id"]


def test_permanent_provider_failure_cannot_be_retried():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-2",
        recipient_id="u1", channel="email", status="failed",
        provider_code="INVALID_RECIPIENT", idempotency_key="permanent-1",
    )
    assert record["status"] == "permanently_undeliverable"
    with pytest.raises(ValueError):
        svc.retry_delivery(
            delivery_id=record["delivery_id"],
            tenant_id="t1", actor_id="admin", reason="Retry",
        )


def test_retry_attempts_and_history_are_tracked():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-3",
        recipient_id="u1", channel="email", status="failed",
        provider_code="TIMEOUT", idempotency_key="retry-1",
    )
    retried = svc.retry_delivery(
        delivery_id=record["delivery_id"],
        tenant_id="t1", actor_id="admin", reason="Temporary timeout",
    )
    assert retried["attempt_count"] == 2
    assert len(retried["retry_history"]) == 2
    assert retried["retry_history"][-1]["reason"] == "Temporary timeout"


def test_retry_limit_is_enforced():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-4",
        recipient_id="u1", channel="email", status="failed",
        provider_code="TIMEOUT", idempotency_key="retry-limit",
    )
    for _ in range(2):
        record = svc.retry_delivery(
            delivery_id=record["delivery_id"],
            tenant_id="t1", actor_id="admin", reason="Temporary failure",
        )
        record["status"] = "failed"
        svc._records[record["delivery_id"]].status = "failed"

    final = svc.retry_delivery(
        delivery_id=record["delivery_id"],
        tenant_id="t1", actor_id="admin", reason="Retry limit reached",
    )
    assert final["status"] == "permanently_undeliverable"
    assert final["attempt_count"] == 3


def test_idempotency_does_not_suppress_different_recipients():
    svc = NotificationDeliveryService()
    first = svc.record_delivery(
        tenant_id="tenant-a", event_ref="INC-10",
        recipient_id="u1", channel="email", status="queued",
        provider_code="", idempotency_key="shared-key",
    )
    second = svc.record_delivery(
        tenant_id="tenant-a", event_ref="INC-10",
        recipient_id="u2", channel="email", status="queued",
        provider_code="", idempotency_key="shared-key",
    )
    assert first["delivery_id"] != second["delivery_id"]


def test_provider_acknowledgement_marks_delivery_delivered():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-20",
        recipient_id="u1", channel="email",
        status="processing", provider_code="",
        idempotency_key="ack-1",
    )

    result = svc.reconcile_provider_acknowledgement(
        delivery_id=record["delivery_id"],
        tenant_id="t1",
        provider="provider-a",
        acknowledgement_id="ack-100",
        provider_status="delivered",
    )

    assert result["status"] == "delivered"
    assert result["duplicate_acknowledgement"] is False


def test_duplicate_provider_acknowledgement_is_idempotent():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-21",
        recipient_id="u1", channel="sms",
        status="processing", provider_code="",
        idempotency_key="ack-2",
    )

    args = {
        "delivery_id": record["delivery_id"],
        "tenant_id": "t1",
        "provider": "provider-a",
        "acknowledgement_id": "ack-200",
        "provider_status": "delivered",
    }

    first = svc.reconcile_provider_acknowledgement(**args)
    second = svc.reconcile_provider_acknowledgement(**args)

    assert first["status"] == "delivered"
    assert second["duplicate_acknowledgement"] is True
    assert len(second["retry_history"]) == len(first["retry_history"])


def test_provider_failure_is_recorded():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-22",
        recipient_id="u1", channel="push",
        status="processing", provider_code="",
        idempotency_key="ack-3",
    )

    result = svc.reconcile_provider_acknowledgement(
        delivery_id=record["delivery_id"],
        tenant_id="t1",
        provider="provider-b",
        acknowledgement_id="ack-300",
        provider_status="failed",
        details="Provider rejected the request",
    )

    assert result["status"] == "failed"
    assert result["failure_reason"] == "Provider rejected the request"


def test_delayed_provider_acknowledgement_is_detected():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="t1", event_ref="INC-23",
        recipient_id="u1", channel="email",
        status="processing", provider_code="",
        idempotency_key="ack-4",
    )

    with svc._open_session() as session:
        row = session.get(
            __import__(
                "app.services.notification_delivery_models",
                fromlist=["NotificationDeliveryRow"],
            ).NotificationDeliveryRow,
            record["delivery_id"],
        )
        row.updated_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        session.commit()

    result = svc.reconcile_delayed_acknowledgements(
        tenant_id="t1", timeout_seconds=60,
    )

    assert result["delayed"] == 1
    assert record["delivery_id"] in result["delivery_ids"]


def test_acknowledgement_cannot_cross_tenant_boundary():
    svc = NotificationDeliveryService()
    record = svc.record_delivery(
        tenant_id="tenant-a", event_ref="INC-24",
        recipient_id="u1", channel="email",
        status="processing", provider_code="",
        idempotency_key="ack-5",
    )

    with pytest.raises(KeyError):
        svc.reconcile_provider_acknowledgement(
            delivery_id=record["delivery_id"],
            tenant_id="tenant-b",
            provider="provider-a",
            acknowledgement_id="ack-500",
            provider_status="delivered",
        )

