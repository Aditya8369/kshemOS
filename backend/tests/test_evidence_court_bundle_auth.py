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
    """Create evidence linked to a real, in-scope incident for bundle tests."""
    incident = incidents.create_incident(
        category="other",
        description="Court bundle CI regression test incident.",
        region="Central Zone",
    )
    case_id = "CASE-CI-COURT-BUNDLE"
    service.ingest_evidence(
        {
            "incident_id": incident["id"],
            "case_id": case_id,
            "title": "Court bundle test exhibit",
            "raw_content": "Verified court bundle test evidence.",
            "file_name": "court-bundle-test.txt",
        }
    )
    return case_id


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
