import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import incidents
from app import security

TOKEN = "test-token-that-is-long-enough-for-security-123456"
client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.fixture(autouse=True)
def clean_store(monkeypatch):
    monkeypatch.setenv("KSHEMOS_API_TOKENS", f'{{"{TOKEN}": "OFF-CMD-METRO"}}')
    monkeypatch.setattr(
        security.incident_notifications,
        "get_registered_officer",
        lambda officer_id: {
            "officer_id": "OFF-CMD-METRO",
            "role": "commander",
            "jurisdiction_id": "JUR-DELHI-METRO",
            "regions": ["North Zone", "East Zone", "Central Zone", "Unspecified"],
        } if officer_id == "OFF-CMD-METRO" else None,
    )
    incidents.reset()
    yield
    incidents.reset()


def create_phishing_incident():
    response = client.post(
        "/api/incidents",
        json={"category": "phishing", "description": "Fake phishing login website", "region": "East Zone"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_playbook_catalog_contains_four_supported_types():
    response = client.get("/api/incidents/playbooks")
    assert response.status_code == 200
    assert len(response.json()["playbooks"]) == 4


def test_start_workflow_and_track_progress():
    incident_id = create_phishing_incident()
    response = client.post(f"/api/incidents/{incident_id}/workflow")
    assert response.status_code == 201
    assert response.json()["playbook_id"] == "phishing"

    workflow = client.get(f"/api/incidents/{incident_id}/workflow").json()
    assert workflow["progress"]["total"] == 4
    assert workflow["progress"]["completed"] == 0


def test_sensitive_step_requires_approval():
    incident_id = create_phishing_incident()
    client.post(f"/api/incidents/{incident_id}/workflow")

    blocked = client.post(
        f"/api/incidents/{incident_id}/workflow/steps/block/complete"
    )
    assert blocked.status_code == 403

    approved = client.post(
        f"/api/incidents/{incident_id}/workflow/steps/block/approve"
    )
    assert approved.status_code == 200

    # The approver cannot execute their own sensitive approval.
    completed = client.post(
        f"/api/incidents/{incident_id}/workflow/steps/block/complete"
    )
    assert completed.status_code == 403


def test_pause_prevents_step_completion_and_resume_restores_it():
    incident_id = create_phishing_incident()
    client.post(f"/api/incidents/{incident_id}/workflow")

    paused = client.post(f"/api/incidents/{incident_id}/workflow/pause")
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    blocked = client.post(
        f"/api/incidents/{incident_id}/workflow/steps/identify/complete"
    )
    assert blocked.status_code == 409

    resumed = client.post(f"/api/incidents/{incident_id}/workflow/resume")
    assert resumed.status_code == 200
    assert resumed.json()["status"] == "active"


def test_assignment_is_recorded():
    incident_id = create_phishing_incident()
    client.post(f"/api/incidents/{incident_id}/workflow")

    response = client.patch(
        f"/api/incidents/{incident_id}/workflow/steps/identify/assign",
        json={"assignee": "OFF-E1"},
    )
    assert response.status_code == 200
    assert response.json()["steps"][0]["assigned_to"] == "OFF-E1"


def test_unknown_incident_returns_404():
    response = client.post("/api/incidents/INC-9999/workflow")
    assert response.status_code == 404


def test_unknown_category_uses_safe_fallback():
    response = client.post(
        "/api/incidents",
        json={"category": "other", "description": "Unclassified report"},
    )
    incident_id = response.json()["id"]

    workflow = client.post(f"/api/incidents/{incident_id}/workflow")
    assert workflow.status_code == 422


def test_existing_incident_data_remains_available():
    incident_id = create_phishing_incident()
    client.post(f"/api/incidents/{incident_id}/workflow")

    incident = incidents.get_incident(incident_id)
    assert incident is not None
    assert incident["category"] == "phishing"
    assert incident["response_workflow"]["playbook_id"] == "phishing"

