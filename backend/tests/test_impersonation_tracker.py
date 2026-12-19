"""Tests for Cross-Platform Digital Identity Impersonation Tracker."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import impersonation as imp_router
from app.services.impersonation_service import (
    analyze_profile_similarity,
    identify_platform_from_url,
)
from app.services.impersonation_store import clear_memory_impersonation_cases
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter
from app.services.persistence import reset_engine_cache
from app.services.url_ssrf_redirect import UrlValidationError

USER_A_TOKEN = "imp-user-a-token-0123456789abcdef"
USER_B_TOKEN = "imp-user-b-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    clear_memory_impersonation_cases()
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                USER_A_TOKEN: {"subject": "imp-user-a", "role": "citizen", "jurisdictions": ["*"]},
                USER_B_TOKEN: {"subject": "imp-user-b", "role": "citizen", "jurisdictions": ["*"]},
            }
        ),
    )
    imp_router.impersonation_rate_limiter = SlidingWindowRateLimiter(max_requests=100, window_seconds=60)
    yield
    clear_memory_impersonation_cases()
    reset_engine_cache()


@pytest.fixture
def client():
    return TestClient(app)


def test_platform_identification_and_invalid_url():
    assert identify_platform_from_url("https://instagram.com/fake_user")["platform"] == "instagram"
    assert identify_platform_from_url("https://www.linkedin.com/in/john")["platform"] == "linkedin"
    assert identify_platform_from_url("https://x.com/handle")["platform"] == "x"
    assert identify_platform_from_url("https://youtube.com/@chan")["platform"] == "youtube"
    assert identify_platform_from_url("https://facebook.com/page")["platform"] == "facebook"

    with pytest.raises(UrlValidationError):
        identify_platform_from_url("javascript:alert(1)")


def test_similarity_analysis_exact_and_lookalike_matching():
    res = analyze_profile_similarity(
        reference_username="rahul_sharma",
        reference_display_name="Rahul Sharma",
        reference_bio="Software engineer in Pune building open source tools",
        suspect_username="rahul_sharm0",
        suspect_display_name="Rahul Sharma",
        suspect_bio="Software engineer in Pune — DM for guaranteed crypto cash!",
    )
    assert res["username_similarity"] >= 0.72
    assert res["display_name_similarity"] == 1.0
    assert res["risk_level"] in {"High", "Critical"}
    ids = {i["id"] for i in res["indicators"]}
    assert "lookalike_username" in ids
    assert "exact_display_name_match" in ids
    assert "misleading_bio_bait" in ids


def test_case_lifecycle_evidence_report_and_ownership_isolation(client, tmp_path, monkeypatch):
    db_file = tmp_path / "imp_test.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("EVIDENCE_DB_PATH", str(db_file))
    reset_engine_cache()

    headers_a = {"Authorization": f"Bearer {USER_A_TOKEN}"}
    headers_b = {"Authorization": f"Bearer {USER_B_TOKEN}"}

    # Auth required
    assert client.get("/api/impersonation/cases").status_code == 401

    # Create case
    created = client.post(
        "/api/impersonation/cases",
        json={
            "title": "IG & X Impersonation",
            "reference_username": "rahul_official",
            "reference_display_name": "Rahul Official",
        },
        headers=headers_a,
    )
    assert created.status_code == 201
    cid = created.json()["id"]

    # Add suspicious profile
    prof = client.post(
        f"/api/impersonation/cases/{cid}/profiles",
        json={
            "profile_url": "https://instagram.com/rahul_officia1",
            "display_name": "Rahul Official",
            "bio": "Free crypto giveaway!",
        },
        headers=headers_a,
    )
    assert prof.status_code == 201
    assert len(prof.json()["profiles"]) == 1

    # Attach evidence via Vault
    png = b"\x89PNG\r\n\x1a\nfake"
    ev = client.post(
        f"/api/impersonation/cases/{cid}/evidence",
        data={"evidence_type": "screenshot"},
        files={"file": ("profile.png", png, "image/png")},
        headers=headers_a,
    )
    assert ev.status_code == 201
    assert ev.json()["evidence_items"][0]["vault_artifact_id"]

    # Update status
    upd = client.patch(
        f"/api/impersonation/cases/{cid}",
        json={"status": "reported_to_platform", "platform_report_reference": "IG-12345"},
        headers=headers_a,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "reported_to_platform"

    # Generate report
    rep = client.get(f"/api/impersonation/cases/{cid}/report", headers=headers_a)
    assert rep.status_code == 200
    assert rep.json()["platforms_involved"] == ["instagram"]
    assert len(rep.json()["evidence_references"]) == 1

    # Isolation check
    assert client.get(f"/api/impersonation/cases/{cid}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/impersonation/cases/{cid}", headers=headers_b).status_code == 404
