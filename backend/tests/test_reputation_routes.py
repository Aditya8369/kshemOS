"""
HTTP route coverage for /api/reputation/* (issue #386).

The reputation router + registry service existed complete but were never
registered, so hash lookup / report / trending all 404'd.
"""
import hashlib

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_reputation_lookup_and_report_routes(client):
    """Report by hash, then look the same hash up; trending lists it."""
    identifier = "+919876543210"
    digest = hashlib.sha256(identifier.encode()).hexdigest()

    reported = client.post(
        "/api/reputation/report",
        json={
            "identifier_hash": digest,
            "identifier_type": "phone",
            "category": "digital_arrest",
        },
    )
    assert reported.status_code == 200

    lookup = client.get(
        "/api/reputation/lookup", params={"identifier_hash": digest}
    )
    assert lookup.status_code == 200

    trending = client.get("/api/reputation/trending")
    assert trending.status_code == 200
    assert "items" in trending.json()


def test_reputation_lookup_without_identifier_400(client):
    """Lookup with neither identifier nor hash surfaces the service 400."""
    response = client.get("/api/reputation/lookup")
    assert response.status_code == 400
