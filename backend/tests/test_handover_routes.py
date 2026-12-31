"""
HTTP route coverage for /api/handover/* (issue #387).

The shift_handover router + digest service existed complete but were
never registered, so briefing and acknowledgment all 404'd.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal
from app.services.handover_digest import _OPEN_SHIFT_INCIDENTS


@pytest.fixture
def client():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_handover_briefing_routes(client):
    """GET and POST /api/handover/briefing both compile a digest."""
    fetched = client.get("/api/handover/briefing")
    assert fetched.status_code == 200

    created = client.post(
        "/api/handover/briefing",
        json={
            "shift_label": "Evening -> Night Watch (20:00 IST)",
            "outgoing_officer": "PI S. Deshmukh",
            "incoming_officer": "PI R. Gokhale",
        },
    )
    assert created.status_code == 200


def test_handover_acknowledge_route(client):
    """Acknowledging a seeded open incident marks it acknowledged."""
    incident_id = _OPEN_SHIFT_INCIDENTS[0]["incident_id"]
    response = client.post(
        f"/api/handover/incidents/{incident_id}/acknowledge",
        json={"officer_name": "PI R. Gokhale"},
    )
    assert response.status_code == 200
    assert response.json()["acknowledged"] is True


def test_handover_acknowledge_unknown_incident_404(client):
    """Acknowledging an unknown incident surfaces the service 404."""
    response = client.post(
        "/api/handover/incidents/INC-DOES-NOT-EXIST/acknowledge",
        json={"officer_name": "PI R. Gokhale"},
    )
    assert response.status_code == 404
