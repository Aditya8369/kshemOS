"""
HTTP route coverage for the /api/guardian/* endpoints (issue #326).

The Guardian Panic Widget calls these routes via gaurdianStore.js; before
this fix the guardian_alert router was never registered in main.py, so
every call returned 404 and SOS dispatch silently fell back to localStorage.
Each test uses its own citizen_id to isolate the in-memory store.
"""
import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import get_current_principal, Principal
from app.services import guardian_notifier


@pytest.fixture
def client(citizen_id, monkeypatch):
    monkeypatch.delenv("KSHEMOS_GUARDIAN_PROVIDER_URL", raising=False)
    monkeypatch.setitem(app.dependency_overrides, get_current_principal,
                        lambda: Principal(role="citizen", subject=citizen_id))
    return TestClient(app)


@pytest.fixture
def citizen_id():
    return f"test-{uuid.uuid4().hex[:8]}"


def test_list_contacts_route(client, citizen_id):
    """GET /api/guardian/contacts returns the citizen's guardian circle."""
    response = client.get("/api/guardian/contacts", params={"citizen_id": citizen_id})
    assert response.status_code == 200
    assert response.json() == []


def test_create_contact_route(client, citizen_id):
    """POST /api/guardian/contacts creates a contact the GET then lists."""
    created = client.post(
        "/api/guardian/contacts",
        json={
            "name": "Meera Nair",
            "relation": "Sister",
            "phone": "+91-9000000001",
            "channel": "SMS",
            "citizen_id": citizen_id,
        },
    )
    assert created.status_code == 200
    guardian = created.json()
    assert guardian["guardian_id"]
    assert guardian["name"] == "Meera Nair"
    assert guardian["phone"] == "+91-9000000001"
    assert guardian["channel"] == "SMS"

    listing = client.get("/api/guardian/contacts", params={"citizen_id": citizen_id})
    assert listing.status_code == 200
    assert [g["guardian_id"] for g in listing.json()] == [guardian["guardian_id"]]


def test_sos_dispatch_route(client, citizen_id):
    """POST /api/guardian/sos notifies the circle and appears in /alerts."""
    client.post(
        "/api/guardian/contacts",
        json={
            "name": "Meera Nair",
            "relation": "Sister",
            "phone": "+91-9000000001",
            "citizen_id": citizen_id,
        },
    )

    sos = client.post(
        "/api/guardian/sos",
        json={
            "scam_score": 90,
            "caller_claims": "Digital Arrest / Authority Threat",
            "caller_number": "+91-8000000002",
            "region": "Delhi",
            "citizen_id": citizen_id,
        },
    )
    assert sos.status_code == 200
    record = sos.json()
    assert record["alert_id"].startswith("SOS-")
    assert record["triage_priority"] == "critical"
    assert record["snapshot"]["active_scam_score"] == 90
    assert record["officer_queue_status"] == "not_requested"
    assert record["mode"] == "simulation"
    assert record["incident_id"] is None
    assert record["guardians_notified"][0]["delivery_status"] == "simulation"
    assert [g["name"] for g in record["guardians_notified"]] == ["Meera Nair"]

    alerts = client.get("/api/guardian/alerts", params={"limit": 5})
    assert alerts.status_code == 200
    assert any(a["alert_id"] == record["alert_id"] for a in alerts.json()["alerts"])


def test_delete_contact_route(client, citizen_id):
    """DELETE /api/guardian/contacts/{id} removes it; a repeat delete 404s."""
    created = client.post(
        "/api/guardian/contacts",
        json={
            "name": "Meera Nair",
            "phone": "+91-9000000001",
            "citizen_id": citizen_id,
        },
    ).json()

    deleted = client.delete(
        f"/api/guardian/contacts/{created['guardian_id']}",
        params={"citizen_id": citizen_id},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    listing = client.get("/api/guardian/contacts", params={"citizen_id": citizen_id})
    assert listing.json() == []

    again = client.delete(
        f"/api/guardian/contacts/{created['guardian_id']}",
        params={"citizen_id": citizen_id},
    )
    assert again.status_code == 404


def test_retry_only_failed_deliveries(client, monkeypatch):
    monkeypatch.setenv("KSHEMOS_GUARDIAN_PROVIDER_URL", "https://provider.test")
    monkeypatch.setenv("KSHEMOS_GUARDIAN_PROVIDER_TOKEN", "test-token")
    submissions = []

    def provider(delivery, *, submit):
        if not submit:
            return "delivered"
        submissions.append(delivery["name"])
        if delivery["name"] == "Retry" and submissions.count("Retry") == 1:
            return "failed"
        return "sent"

    monkeypatch.setattr(guardian_notifier, "_provider_status", provider)
    for name in ("First", "Retry"):
        response = client.post("/api/guardian/contacts", json={"name": name, "phone": "12345678"})
        assert response.status_code == 200
    record = client.post("/api/guardian/sos", json={"caller_claims": "Test"}).json()
    assert record["officer_queue_status"] == "incident_created"
    assert guardian_notifier.incidents.find_incident(record["incident_id"]) is not None
    path = f"/api/guardian/alerts/{record['alert_id']}"
    retried = client.post(f"{path}/retry")
    assert retried.status_code == 200
    assert submissions == ["First", "Retry", "Retry"]
    client.post(f"{path}/retry")
    assert submissions == ["First", "Retry", "Retry"]
    refreshed = client.get(path).json()
    assert [contact["delivery_status"] for contact in refreshed["guardians_notified"]] == ["delivered", "delivered"]

    monkeypatch.setitem(app.dependency_overrides, get_current_principal,
                        lambda: Principal(role="citizen", subject="other-citizen"))
    assert client.get(path).status_code == 404
    assert client.get("/api/guardian/alerts").json() == {"alerts": []}
    assert client.get("/api/guardian/contacts").json() == []
    assert client.delete(f"/api/guardian/contacts/{record['guardians_notified'][0]['guardian_id']}").status_code == 404
