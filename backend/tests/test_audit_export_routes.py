"""
HTTP route coverage for the case-audit chain endpoints (issue #383).

audit_export.py (`/{incident_id}` chain routes) was never registered, and
it shares prefix /api/audit with the registered audit.py exact routes
(/events, /integrity). Registration order must keep the exact routes
winning over `GET /{incident_id}` — these tests pin both.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.jwt_auth_ratelimit import jwt_auth_service


@pytest.fixture
def client():
    token = jwt_auth_service.issue_token(
        subject="audit-export-test-admin",
        role="admin",
    )
    return TestClient(
        app,
        headers={"Authorization": f"Bearer {token}"},
    )


def test_registered_audit_exact_routes_still_win(client):
    """audit.py exact routes must not be shadowed by audit_export's param route."""
    events = client.get("/api/audit/events")
    assert events.status_code == 200
    body = events.json()
    assert "items" in body and "pages" in body  # AuditEventListResponse

    integrity = client.get("/api/audit/integrity")
    assert integrity.status_code == 200
    assert "valid" in integrity.json()  # AuditIntegrityResponse


def test_audit_chain_record_and_fetch(client):
    """POST an event, then GET the incident chain back."""
    incident_id = "INC-AUDIT-383"
    created = client.post(
        f"/api/audit/{incident_id}/events",
        json={
            "actor": "OFF-DELHI-101",
            "actor_role": "officer",
            "action": "INCIDENT_TRIAGED",
            "from_state": "new",
            "to_state": "triaged",
        },
    )
    assert created.status_code == 200
    assert "entry" in created.json()

    chain = client.get(f"/api/audit/{incident_id}")
    assert chain.status_code == 200
    body = chain.json()
    assert body["incident_id"] == incident_id
    assert len(body["entries"]) >= 1
    assert "verification" in body


def test_audit_chain_export(client):
    """POST /{incident_id}/export builds an interagency dossier."""
    incident_id = "INC-AUDIT-383-EXPORT"
    client.post(
        f"/api/audit/{incident_id}/events",
        json={
            "actor": "OFF-DELHI-101",
            "action": "INCIDENT_TRIAGED",
            "from_state": "new",
            "to_state": "triaged",
        },
    )
    exported = client.post(
        f"/api/audit/{incident_id}/export",
        json={"target_agency": "I4C", "exported_by": "Duty Officer"},
    )
    assert exported.status_code == 200
