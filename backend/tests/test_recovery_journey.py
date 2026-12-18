"""Tests for Cybercrime Victim Recovery Journey & Action Tracker."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import recovery as recovery_router
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.persistence import reset_engine_cache
from app.services.recovery_engine import INCIDENT_CATEGORIES
from app.services.recovery_store import clear_memory_recovery_journeys

CITIZEN_A_TOKEN = "recovery-citizen-a-token-0123456789"
CITIZEN_B_TOKEN = "recovery-citizen-b-token-0123456789"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    clear_memory_recovery_journeys()
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                CITIZEN_A_TOKEN: {"subject": "victim-a", "role": "citizen", "jurisdictions": ["*"]},
                CITIZEN_B_TOKEN: {"subject": "victim-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    recovery_router.recovery_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    clear_memory_recovery_journeys()
    reset_engine_cache()


@pytest.fixture
def client():
    return TestClient(app)


def test_list_categories_returns_all_supported_categories(client):
    resp = client.get("/api/recovery/categories")
    assert resp.status_code == 200
    data = resp.json()
    ids = {c["id"] for c in data["incident_categories"]}
    assert ids == set(INCIDENT_CATEGORIES.keys())
    assert "does not guarantee financial recovery" in data["safety_disclaimer"]


def test_requires_authentication_on_all_private_endpoints(client):
    assert client.get("/api/recovery/journeys").status_code == 401
    assert client.post("/api/recovery/journeys", json={"incident_category": "upi_payment_fraud"}).status_code == 401
    assert client.get("/api/recovery/journeys/rcvy-123").status_code == 401
    assert client.patch("/api/recovery/journeys/rcvy-123", json={"summary_note": "x"}).status_code == 401
    assert client.patch("/api/recovery/journeys/rcvy-123/actions/act-1", json={"status": "completed"}).status_code == 401
    assert client.post("/api/recovery/journeys/rcvy-123/notes", json={"note_text": "test"}).status_code == 401
    assert client.delete("/api/recovery/journeys/rcvy-123").status_code == 401


def test_create_journey_validation_and_personalized_action_plan(client):
    headers = {"Authorization": f"Bearer {CITIZEN_A_TOKEN}"}

    # Reject unknown category
    bad_cat = client.post(
        "/api/recovery/journeys",
        json={"incident_category": "unknown_category"},
        headers=headers,
    )
    assert bad_cat.status_code == 422

    # Reject bad date format
    bad_date = client.post(
        "/api/recovery/journeys",
        json={"incident_category": "upi_payment_fraud", "incident_date": "17-12-2026"},
        headers=headers,
    )
    assert bad_date.status_code == 422

    # Create UPI fraud journey with financial loss
    created = client.post(
        "/api/recovery/journeys",
        json={
            "incident_category": "upi_payment_fraud",
            "incident_date": "2026-12-16",
            "financial_loss_occurred": True,
            "account_or_device_compromised": False,
            "official_complaint_submitted": False,
            "summary_note": "Fake QR merchant collect request.",
        },
        headers=headers,
    )
    assert created.status_code == 201
    data = created.json()
    assert data["progress_percentage"] == 0
    assert data["completed_actions"] == 0
    assert data["pending_actions"] == data["total_actions"]
    assert data["total_actions"] >= 5

    action_keys = {a["action_key"] for a in data["actions"]}
    assert "call_1930_helpline" in action_keys
    assert "freeze_cards_and_bank_channels" in action_keys
    assert "file_ncrp_complaint" in action_keys
    assert "preserve_digital_evidence" in action_keys

    # Verify KshemOS module integration keys
    view_keys = {a["kshemos_view_key"] for a in data["actions"] if a["kshemos_view_key"]}
    assert "emergency-killswitch" in view_keys
    assert "evidence-upload" in view_keys
    assert "portal" in view_keys


def test_action_status_progress_notes_and_timeline_updates(client):
    headers = {"Authorization": f"Bearer {CITIZEN_A_TOKEN}"}
    created = client.post(
        "/api/recovery/journeys",
        json={
            "incident_category": "remote_access_scam",
            "financial_loss_occurred": True,
            "account_or_device_compromised": True,
            "official_complaint_submitted": False,
        },
        headers=headers,
    ).json()
    journey_id = created["id"]
    actions = created["actions"]
    total = len(actions)

    # Mark first action in_progress -> progress remains 0%
    p1 = client.patch(
        f"/api/recovery/journeys/{journey_id}/actions/{actions[0]['id']}",
        json={"status": "in_progress"},
        headers=headers,
    )
    assert p1.status_code == 200
    assert p1.json()["in_progress_actions"] == 1
    assert p1.json()["progress_percentage"] == 0

    # Mark first action completed -> progress updates dynamically
    p2 = client.patch(
        f"/api/recovery/journeys/{journey_id}/actions/{actions[0]['id']}",
        json={"status": "completed"},
        headers=headers,
    )
    assert p2.status_code == 200
    assert p2.json()["completed_actions"] == 1
    assert p2.json()["progress_percentage"] == int(round((1 / total) * 100))
    assert p2.json()["actions"][0]["completed_at"] is not None

    # Add follow-up note
    note_resp = client.post(
        f"/api/recovery/journeys/{journey_id}/notes",
        json={"note_text": "Called 1930 and spoke to bank nodal desk.", "follow_up_date": "2026-12-20"},
        headers=headers,
    )
    assert note_resp.status_code == 201
    note_data = note_resp.json()
    assert len(note_data["notes"]) == 1
    assert note_data["follow_up_date"] == "2026-12-20"
    assert note_data["latest_activity"]["event_type"] == "note_added"

    # Update complaint reference number
    ref_resp = client.patch(
        f"/api/recovery/journeys/{journey_id}",
        json={"official_complaint_submitted": True, "complaint_reference_number": "NCRP-2026-998877"},
        headers=headers,
    )
    assert ref_resp.status_code == 200
    assert ref_resp.json()["complaint_reference_number"] == "NCRP-2026-998877"
    assert ref_resp.json()["official_complaint_submitted"] is True


def test_user_ownership_isolation_and_invalid_ids(client):
    headers_a = {"Authorization": f"Bearer {CITIZEN_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {CITIZEN_B_TOKEN}"}

    created = client.post(
        "/api/recovery/journeys",
        json={"incident_category": "phishing_fake_website"},
        headers=headers_a,
    ).json()
    journey_id = created["id"]
    action_id = created["actions"][0]["id"]

    # Citizen B cannot list, view, update, add notes, or delete Citizen A's journey
    assert client.get("/api/recovery/journeys", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/recovery/journeys/{journey_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/recovery/journeys/{journey_id}/actions/{action_id}",
            json={"status": "completed"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/recovery/journeys/{journey_id}/notes",
            json={"note_text": "Unauthorized"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/recovery/journeys/{journey_id}", headers=headers_b).status_code == 404

    # Manipulated / non-existent action ID returns 404
    assert (
        client.patch(
            f"/api/recovery/journeys/{journey_id}/actions/act-nonexistent",
            json={"status": "completed"},
            headers=headers_a,
        ).status_code
        == 404
    )


def test_sqlite_database_persistence_for_recovery_journeys(client, tmp_path, monkeypatch):
    db_file = tmp_path / "recovery_test.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("EVIDENCE_DB_PATH", str(db_file))
    reset_engine_cache()

    headers_a = {"Authorization": f"Bearer {CITIZEN_A_TOKEN}"}
    created = client.post(
        "/api/recovery/journeys",
        json={"incident_category": "identity_theft", "account_or_device_compromised": True},
        headers=headers_a,
    )
    assert created.status_code == 201
    jid = created.json()["id"]
    aid = created.json()["actions"][0]["id"]

    # Complete action & verify persisted in SQLite
    updated = client.patch(
        f"/api/recovery/journeys/{jid}/actions/{aid}",
        json={"status": "completed"},
        headers=headers_a,
    )
    assert updated.status_code == 200
    assert updated.json()["completed_actions"] == 1

    listed = client.get("/api/recovery/journeys", headers=headers_a)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["completed_actions"] == 1

    # Delete journey
    deleted = client.delete(f"/api/recovery/journeys/{jid}", headers=headers_a)
    assert deleted.status_code == 200
    assert client.get("/api/recovery/journeys", headers=headers_a).json()["total"] == 0
