from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import notification_delivery as notification_delivery_router
from app.security import Principal, get_current_principal
from app.services.notification_delivery import NotificationDeliveryService


@pytest.fixture
def notification_client(tmp_path, monkeypatch):
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides.clear()
    service = NotificationDeliveryService(
        database_url=f"sqlite:///{tmp_path / 'notification-admin-routes.db'}"
    )
    monkeypatch.setattr(
        notification_delivery_router,
        "notification_delivery_service",
        service,
    )
    try:
        with TestClient(app) as client:
            yield client, service
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


def test_lease_diagnostics_require_a_verified_administrator(
    notification_client, monkeypatch
):
    client, _ = notification_client
    path = "/api/notifications/delivery/leases"
    headers = {"X-Tenant-ID": "tenant-a"}

    assert client.get(path, headers=headers).status_code == 401

    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_principal,
        lambda: Principal(role="responder", subject="responder-1"),
    )
    assert client.get(path, headers=headers).status_code == 403


def test_admin_lease_recovery_is_tenant_scoped_and_audited(
    notification_client, monkeypatch
):
    client, service = notification_client
    principal = Principal(
        role="admin",
        subject="verified-admin",
        officer_id="verified-admin",
    )
    monkeypatch.setitem(
        app.dependency_overrides,
        get_current_principal,
        lambda: principal,
    )
    now = datetime.now(timezone.utc) - timedelta(minutes=1)
    tenant_a_delivery = service.record_delivery(
        tenant_id="tenant-a",
        event_ref="INC-201",
        recipient_id="user-a",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="tenant-a-delivery",
    )
    tenant_b_delivery = service.record_delivery(
        tenant_id="tenant-b",
        event_ref="INC-202",
        recipient_id="user-b",
        channel="email",
        status="queued",
        provider_code="",
        idempotency_key="tenant-b-delivery",
    )
    for delivery in (tenant_a_delivery, tenant_b_delivery):
        assert service.claim_due_delivery(
            delivery_id=delivery["delivery_id"],
            worker_id="worker",
            lease_seconds=1,
            now=now,
        )

    diagnostics = client.get(
        "/api/notifications/delivery/leases",
        headers={"X-Tenant-ID": "tenant-a"},
    )
    assert diagnostics.status_code == 200
    assert [
        lease["delivery_id"] for lease in diagnostics.json()["leases"]
    ] == [tenant_a_delivery["delivery_id"]]
    assert diagnostics.json()["leases"][0]["lease_state"] == "expired"

    recovery_path = (
        f"/api/notifications/delivery/{tenant_a_delivery['delivery_id']}"
        "/recover-expired-lease"
    )
    body = {"reason": "Confirmed worker failure"}
    assert client.post(
        recovery_path,
        headers={"X-Tenant-ID": "tenant-b"},
        json=body,
    ).status_code == 404

    recovered = client.post(
        recovery_path,
        headers={"X-Tenant-ID": "tenant-a"},
        json=body,
    )
    assert recovered.status_code == 200
    assert recovered.json()["recovered"] is True
    assert recovered.json()["audit"]["actor_id"] == "verified-admin"
    assert recovered.json()["audit"]["previous_status"] == "processing"
    assert recovered.json()["audit"]["new_status"] == "queued"

    audit = client.get(
        "/api/notifications/delivery/lease-recoveries",
        headers={"X-Tenant-ID": "tenant-a"},
    )
    assert audit.status_code == 200
    assert audit.json()["recoveries"][0]["reason"] == "Confirmed worker failure"
