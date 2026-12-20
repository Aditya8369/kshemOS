"""
Citizen credential exchange flow for the guardian gate (issue #413).

A supervisor principal can mint a citizen JWT via POST /api/auth/token;
that JWT then passes guardian_owner on /api/guardian/contacts. Officer
tokens minting for another subject are rejected (403) by design.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

SUPERVISOR = "guardian-supervisor-token-0123456"
OFFICER = "guardian-officer-token-0123456789"


@pytest.fixture(autouse=True)
def auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"sup-413","role":"supervisor","jurisdictions":["*"]},'
        '"%s":{"subject":"off-413","role":"officer","jurisdictions":["*"]}}'
        % (SUPERVISOR, OFFICER),
    )


@pytest.fixture
def client():
    return TestClient(app)


def test_supervisor_mints_citizen_jwt_that_passes_guardian_gate(client):
    """Supervisor exchange -> citizen JWT -> guardian contacts 200."""
    issued = client.post(
        "/api/auth/token",
        json={"subject": "citizen-guardian", "role": "citizen"},
        headers={"Authorization": f"Bearer {SUPERVISOR}"},
    )
    assert issued.status_code == 200
    citizen_jwt = issued.json()["access_token"]

    contacts = client.get(
        "/api/guardian/contacts",
        headers={"Authorization": f"Bearer {citizen_jwt}"},
    )
    assert contacts.status_code == 200


def test_officer_token_rejected_by_guardian_gate(client):
    """Officer principals get 403 from the citizen gate (by design)."""
    response = client.get(
        "/api/guardian/contacts",
        headers={"Authorization": f"Bearer {OFFICER}"},
    )
    assert response.status_code == 403
