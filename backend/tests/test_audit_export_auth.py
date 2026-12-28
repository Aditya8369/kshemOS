"""Regression #806: inter-agency audit chain endpoints require verified principals."""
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


def test_anonymous_cannot_read_append_or_export():
    client = TestClient(app)
    assert client.get("/api/audit/INC-4082").status_code == 401
    assert client.post(
        "/api/audit/INC-4082/events",
        json={"actor": "X", "action": "a", "from_state": "s", "to_state": "e"},
    ).status_code == 401
    assert client.post("/api/audit/INC-4082/export", json={}).status_code == 401
    assert client.post("/api/audit/verify-bundle", json={"entries": []}).status_code == 401


def test_actor_identity_derived_from_verified_principal():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-VERIFIED", officer_id="OFF-VERIFIED"
    )
    client = TestClient(app)
    r = client.post(
        "/api/audit/INC-806/events",
        json={
            "actor": "FORGED-ACTOR",
            "actor_role": "commander",
            "action": "custody_transfer",
            "from_state": "active",
            "to_state": "transferred",
        },
    )
    assert r.status_code == 200
    entry = r.json()["entry"]
    assert entry["actor"] == "OFF-VERIFIED"
    assert entry["actor_role"] == "officer"


def test_dossier_export_restricted_to_supervisor_and_above():
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-1", officer_id="OFF-1"
    )
    client = TestClient(app)
    assert client.post("/api/audit/INC-806/export", json={}).status_code == 403

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="commander", subject="CMD-1", officer_id="CMD-1"
    )
    r = client.post("/api/audit/INC-806/export", json={})
    assert r.status_code == 200
    assert r.json()["dossier"]["dossier_version"] == "kshemos-audit-dossier-v1"
    assert r.json()["dossier"]["exported_by"] == "CMD-1"
