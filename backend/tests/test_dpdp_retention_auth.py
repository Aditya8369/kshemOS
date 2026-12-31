"""Regression #741: DPDP retention/erasure endpoints require verified principal."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'dpdp.db'}")
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_anonymous_cannot_register_sweep_or_place_hold():
    client = TestClient(app)
    assert client.post(
        "/api/dpdp/retention/register",
        json={"record_id": "PII-1", "pii_payload": "secret"},
    ).status_code == 401
    assert client.post(
        "/api/dpdp/retention/sweep",
        json={"dry_run": False, "actor_id": "anon"},
    ).status_code == 401
    assert client.post(
        "/api/dpdp/retention/PII-1/holds",
        json={"hold_id": "H-1", "actor_id": "anon"},
    ).status_code == 401
    assert client.get("/api/dpdp/retention/tombstones").status_code == 401


def test_actor_derived_from_verified_principal():
    client = TestClient(app)
    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="admin", subject="ADM-VERIFIED", officer_id="ADM-VERIFIED"
    )
    r = client.post(
        "/api/dpdp/retention/register",
        json={"record_id": "PII-1", "pii_payload": "secret"},
    )
    assert r.status_code == 200
    r = client.post(
        "/api/dpdp/retention/sweep",
        json={"dry_run": False, "actor_id": "FORGED"},
    )
    assert r.status_code == 200
