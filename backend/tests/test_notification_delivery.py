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
