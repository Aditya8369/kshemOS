"""Tests for Cyberbullying & Digital Extortion Response Center."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import cyberbullying as cb_router
from app.services.cyberbullying_store import clear_memory_cyberbullying_cases
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.persistence import reset_engine_cache
from app.services.recovery_store import clear_memory_recovery_journeys

VICTIM_A_TOKEN = "cb-victim-a-token-0123456789abcdef"
VICTIM_B_TOKEN = "cb-victim-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    clear_memory_cyberbullying_cases()
    clear_memory_recovery_journeys()
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                VICTIM_A_TOKEN: {"subject": "cb-victim-a", "role": "citizen", "jurisdictions": ["*"]},
                VICTIM_B_TOKEN: {"subject": "cb-victim-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    cb_router.cyberbullying_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    clear_memory_cyberbullying_cases()
    clear_memory_recovery_journeys()
    reset_engine_cache()


@pytest.fixture
def client():
    return TestClient(app)


def test_requires_authentication(client):
    assert client.get("/api/cyberbullying/cases").status_code == 401
    assert client.post("/api/cyberbullying/cases", json={}).status_code == 401
    assert client.get("/api/cyberbullying/cases/cbcase-1").status_code == 401


def test_case_lifecycle_incidents_evidence_classification_and_complaint(client):
    headers_a = {"Authorization": f"Bearer {VICTIM_A_TOKEN}"}

    # 1. Create case
    created = client.post(
        "/api/cyberbullying/cases",
        json={
            "title": "Instagram Sextortion Threat",
            "category": "sextortion_blackmail",
            "platform": "Instagram",
            "incident_date": "2026-12-17",
            "account_handle": "@extort_fake_99",
            "description": "Threatening to leak morphed photos unless I pay Rs 10000.",
        },
        headers=headers_a,
    )
    assert created.status_code == 201
    case_data = created.json()
    case_id = case_data["id"]
    assert case_data["recovery_journey_id"] is not None
    assert case_data["recovery_progress"]["progress_percentage"] == 0
    assert len(case_data["incidents"]) == 1

    # 2. Add related incident
    added = client.post(
        f"/api/cyberbullying/cases/{case_id}/incidents",
        json={
            "category": "cyberstalking",
            "platform": "WhatsApp",
            "incident_date": "2026-12-18",
            "description": "Blocked him on Instagram, now he keeps messaging from a new number.",
        },
        headers=headers_a,
    )
    assert added.status_code == 201
    assert len(added.json()["incidents"]) == 2

    # 3. Attach valid PNG evidence (Vault integration)
    png_bytes = b"\x89PNG\r\n\x1a\nfakepngdata"
    ev_resp = client.post(
        f"/api/cyberbullying/cases/{case_id}/evidence",
        data={"evidence_type": "screenshot"},
        files={"file": ("threat.png", png_bytes, "image/png")},
        headers=headers_a,
    )
    assert ev_resp.status_code == 201
    ev_items = ev_resp.json()["evidence_items"]
    assert len(ev_items) == 1
    assert len(ev_items[0]["sha256_hash"]) == 64
    assert ev_items[0]["vault_artifact_id"]

    # Reject invalid file type
    bad_ev = client.post(
        f"/api/cyberbullying/cases/{case_id}/evidence",
        data={"evidence_type": "screenshot"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=headers_a,
    )
    assert bad_ev.status_code == 400

    # 4. AI-assisted classification (graceful fallback when no API key)
    cls_resp = client.post(
        f"/api/cyberbullying/cases/{case_id}/classify",
        json={"description": "Threatening to leak morphed photos unless I pay."},
        headers=headers_a,
    )
    assert cls_resp.status_code == 200
    assert cls_resp.json()["risk_level"] == "High Risk"
    assert cls_resp.json()["ai_status"] == "not_configured"

    # 5. Complaint draft generation
    draft_resp = client.post(
        f"/api/cyberbullying/cases/{case_id}/complaint-draft",
        json={"complainant_name": "", "complainant_phone": ""},
        headers=headers_a,
    )
    assert draft_resp.status_code == 200
    assert "Complainant Name" in draft_resp.json()["missing_fields"]
    assert ev_items[0]["sha256_hash"] in draft_resp.json()["draft_text"]

    # 6. Archive case
    arch = client.patch(
        f"/api/cyberbullying/cases/{case_id}",
        json={"status": "archived"},
        headers=headers_a,
    )
    assert arch.status_code == 200
    assert arch.json()["status"] == "archived"


def test_ownership_isolation_and_sqlite_persistence(client, tmp_path, monkeypatch):
    db_file = tmp_path / "cb_test.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("EVIDENCE_DB_PATH", str(db_file))
    reset_engine_cache()

    headers_a = {"Authorization": f"Bearer {VICTIM_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {VICTIM_B_TOKEN}"}

    created = client.post(
        "/api/cyberbullying/cases",
        json={
            "title": "Fake Profile Harassment",
            "category": "fake_profile_harassment",
            "platform": "Facebook",
            "description": "Fake account using my photo and harassing friends.",
        },
        headers=headers_a,
    )
    assert created.status_code == 201
    case_id = created.json()["id"]

    # Victim B cannot access, update, or delete Victim A's case
    assert client.get("/api/cyberbullying/cases", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/cyberbullying/cases/{case_id}", headers=headers_b).status_code == 404
    assert client.patch(f"/api/cyberbullying/cases/{case_id}", json={"status": "archived"}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/cyberbullying/cases/{case_id}", headers=headers_b).status_code == 404
