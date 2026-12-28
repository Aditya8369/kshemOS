"""Regression #805: threat-mesh broadcast drafting and commander signoff require verified roles."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture(autouse=True)
def _clean_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


POLY = {
    "type": "Polygon",
    "coordinates": [[[77.20, 28.60], [77.25, 28.60], [77.25, 28.65], [77.20, 28.65], [77.20, 28.60]]],
}
DRAFT = {"polygon_geojson": POLY, "title": "T", "summary_guidance": "S", "urgency": "critical"}


def _draft(client):
    return client.post("/api/threat-mesh/broadcast-advisories", json=DRAFT)


def test_anonymous_cannot_draft_or_sign_off():
    client = TestClient(app)
    assert client.post("/api/threat-mesh/broadcast-advisories", json=DRAFT).status_code == 401
    assert client.post(
        "/api/threat-mesh/advisories/ADV-1/signoff",
        json={"action": "approve_publish"},
    ).status_code == 401


def test_officer_can_draft_but_cannot_sign_off():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    r = _draft(client)
    assert r.status_code == 201 or r.status_code == 200
    adv_id = r.json().get("advisory_id")
    assert adv_id
    r2 = client.post(
        f"/api/threat-mesh/advisories/{adv_id}/signoff",
        json={"action": "approve_publish", "commander_badge_id": "FORGED", "commander_name": "FORGED"},
    )
    assert r2.status_code == 403


def test_commander_signoff_derives_badge_from_verified_principal():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    adv_id = _draft(client).json()["advisory_id"]

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="commander", subject="CMD-VERIFIED", officer_id="CMD-VERIFIED"
    )
    r = client.post(
        f"/api/threat-mesh/advisories/{adv_id}/signoff",
        json={"action": "approve_publish", "commander_badge_id": "FORGED", "commander_name": "FORGED"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "PUBLISHED_ACTIVE"
    assert r.json()["approved_by_commander_badge"] == "CMD-VERIFIED"
