from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.services import incidents


def test_report_receipt_tracks_officer_updates_and_replays():
    client = TestClient(app)
    headers = {"Tracking-Token": str(uuid4())}
    reports = "/api/citizen/tracked-reports"
    payload = {"reporter_name": "Test", "category": "scam_call", "description": "Test report"}

    response = client.post(reports, json=payload, headers=headers)
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["status"] == "received"
    assert client.post(reports, json=payload, headers=headers).json() == receipt
    matches = [item for item in incidents.get_feed()["incidents"] if item["report_id"] == receipt["report_id"]]
    assert len(matches) == 1

    incidents.update_incident(matches[0]["id"], {"status": "in_progress"})
    assert client.get(f"{reports}/receipt", headers=headers).json()["status"] == "under_review"
    incidents.update_incident(matches[0]["id"], {"status": "resolved"})
    closed = client.get(f"{reports}/receipt", headers=headers).json()
    assert [event["status"] for event in closed["timeline"]] == ["received", "under_review", "closed"]
    assert client.get(f"{reports}/receipt", headers={"Tracking-Token": str(uuid4())}).status_code == 404
