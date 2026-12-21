"""Tests for Official Identity & Contact Authenticity Verifier."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import identity_verifier as idv_router
from app.services.identity_verifier_service import (
    reset_registry_and_history,
    verify_identifier,
)
from app.services.jwt_auth_ratelimit import SlidingWindowRateLimiter

CITIZEN_TOKEN = "idv-citizen-token-0123456789abcdef"
ADMIN_TOKEN = "idv-admin-token-0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):
    reset_registry_and_history()
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        json.dumps(
            {
                CITIZEN_TOKEN: {"subject": "idv-citizen", "role": "citizen", "jurisdictions": ["*"]},
                ADMIN_TOKEN: {"subject": "idv-admin", "role": "admin", "jurisdictions": ["*"]},
            }
        ),
    )
    idv_router.verifier_rate_limiter = SlidingWindowRateLimiter(max_requests=50, window_seconds=60)
    yield
    reset_registry_and_history()


@pytest.fixture
def client():
    return TestClient(app)


def test_domain_email_phone_upi_and_org_verification():
    # Exact official domain match (from authoritative official_contacts seed)
    dom_ok = verify_identifier("domain", "https://cybercrime.gov.in/Webform")
    assert dom_ok["status"] == "Verified Match"

    # Lookalike domain
    dom_sim = verify_identifier("domain", "cybercr1me.gov.in")
    assert dom_sim["status"] == "Suspicious Similarity"

    # Unknown domain is Unverified (never labeled fraudulent automatically)
    dom_unk = verify_identifier("domain", "some-random-blog.org")
    assert dom_unk["status"] == "Unverified"

    # Official email domain match vs invalid email
    em_ok = verify_identifier("email", "helpdesk@cybercrime.gov.in")
    assert em_ok["status"] == "Verified Match"
    em_bad = verify_identifier("email", "not-an-email")
    assert em_bad["status"] == "Insufficient Information"

    # Phone match (1930)
    ph_ok = verify_identifier("phone", "1930")
    assert ph_ok["status"] == "Verified Match"

    # UPI format validation
    upi_bad = verify_identifier("upi", "invalid-upi")
    assert upi_bad["status"] == "Insufficient Information"
    upi_unk = verify_identifier("upi", "merchant@okaxis")
    assert upi_unk["status"] == "Unverified"


def test_registry_admin_rbac_version_history_and_duplicate_prevention(client):
    citizen_headers = {"Authorization": f"Bearer {CITIZEN_TOKEN}"}
    admin_headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}

    payload = {
        "name": "Example Public Authority",
        "category": "government",
        "official_domains": ["example-auth.gov.in"],
        "official_email_domains": ["example-auth.gov.in"],
        "official_phones": ["+911800112233"],
        "sources": ["https://example-auth.gov.in/contact"],
    }

    # Citizen cannot add registry records
    assert client.post("/api/identity-verifier/registry", json=payload, headers=citizen_headers).status_code == 403

    # Admin can add
    created = client.post("/api/identity-verifier/registry", json=payload, headers=admin_headers)
    assert created.status_code == 201
    org_id = created.json()["org_id"]

    # Duplicate organization prevented
    dup = client.post("/api/identity-verifier/registry", json=payload, headers=admin_headers)
    assert dup.status_code == 400

    # Admin update increments version and records history
    upd = client.patch(
        f"/api/identity-verifier/registry/{org_id}",
        json={"status": "disputed"},
        headers=admin_headers,
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert len(upd.json()["version_history"]) == 1

    # Disputed record no longer returns Verified Match
    v = client.post(
        "/api/identity-verifier/verify",
        json={"identifier_type": "domain", "value": "example-auth.gov.in"},
        headers=citizen_headers,
    )
    assert v.status_code == 200
    assert v.json()["status"] == "Unverified"

    # History requires auth and returns real stats
    assert client.get("/api/identity-verifier/history").status_code == 401
    hist = client.get("/api/identity-verifier/history", headers=citizen_headers)
    assert hist.status_code == 200
    assert hist.json()["stats"]["total_requests"] == 1
