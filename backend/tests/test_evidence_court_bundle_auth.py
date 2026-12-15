"""
HTTP regression tests for gated case evidence endpoints (issue #410).

verify-integrity and court-bundle ZIP previously had no principal
dependency while every sibling evidence route required one.
"""
import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import incidents
from app.services import evidence as service

TOKEN = "court-bundle-test-token-0123456789ab"


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"sup-1","role":"supervisor","jurisdictions":["Central Zone"]}}' % TOKEN,
    )
    service.reset()
    incidents.reset()
    incidents.seed_sample_evidence_incidents()
    yield
    service.reset()
    incidents.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def seeded_case_id():
    items = service.list_evidence()
    assert items, "seeded evidence expected"
    return items[0].get("case_id") or items[0].get("incident_id")


def test_court_bundle_requires_auth(client, seeded_case_id):
    """Unauthenticated court-bundle download is rejected."""
    response = client.get(f"/api/evidence/cases/{seeded_case_id}/court-bundle")
    assert response.status_code == 401


def test_verify_integrity_requires_auth(client, seeded_case_id):
    """Unauthenticated case integrity check is rejected."""
    response = client.get(f"/api/evidence/cases/{seeded_case_id}/verify-integrity")
    assert response.status_code == 401


def test_court_bundle_with_auth(client, seeded_case_id):
    """Authenticated bundle download succeeds for an accessible case."""
    response = client.get(
        f"/api/evidence/cases/{seeded_case_id}/court-bundle",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
