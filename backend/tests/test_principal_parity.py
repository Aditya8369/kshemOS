"""
Credential parity between the two principal resolvers (issue #519).

get_current_principal accepts JWT / ACCESS_TOKENS / API_TOKENS (officer),
but resolve_principal (behind require_permission, used by DPDP) only
tried JWT/ACCESS — the same officer token scored 200 on incidents and
503 on DPDP under an API_TOKENS-only deployment.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import incidents

OFFICER = "parity-officer-token-0123456789abc"
ACCESS = "parity-access-token-0123456789abcd"


@pytest.fixture(autouse=True)
def seed():
    incidents.seed_sample_evidence_incidents()
    yield
    incidents.reset()


@pytest.fixture
def client():
    return TestClient(app)


def test_officer_api_token_works_on_both_gates(client, monkeypatch):
    """API_TOKENS-only: incidents 200 and DPDP sanitize 200 with same token."""
    monkeypatch.setenv("KSHEMOS_ACCESS_TOKENS", "")
    monkeypatch.setenv("KSHEMOS_API_TOKENS", '{"%s": "OFF-SUP-DELHI"}' % OFFICER)
    headers = {"Authorization": f"Bearer {OFFICER}"}

    assert client.get("/api/incidents", headers=headers).status_code == 200
    sanitized = client.post(
        "/api/dpdp/sanitize", json={"text": "Aadhaar 4829 1042 8492"}, headers=headers
    )
    assert sanitized.status_code == 200


def test_access_token_still_works_on_both_gates(client, monkeypatch):
    """ACCESS_TOKENS-only: incidents and DPDP both accept the access token."""
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"sup-parity","role":"supervisor","jurisdictions":["*"]}}' % ACCESS,
    )
    monkeypatch.setenv("KSHEMOS_API_TOKENS", "")
    headers = {"Authorization": f"Bearer {ACCESS}"}

    assert client.get("/api/incidents", headers=headers).status_code == 200
    sanitized = client.post(
        "/api/dpdp/sanitize", json={"text": "PAN ABCDE1234F"}, headers=headers
    )
    assert sanitized.status_code == 200


def test_unauthenticated_still_rejected_on_both(client, monkeypatch):
    """No header and garbage bearer stay rejected on both gates."""
    monkeypatch.setenv("KSHEMOS_API_TOKENS", '{"%s": "OFF-SUP-DELHI"}' % OFFICER)

    assert client.get("/api/incidents").status_code == 401
    assert client.post("/api/dpdp/sanitize", json={"text": "x"}).status_code == 401
    garbage = {"Authorization": "Bearer not-a-real-token-0123456789"}
    assert client.get("/api/incidents", headers=garbage).status_code == 401
    assert client.post("/api/dpdp/sanitize", json={"text": "x"}, headers=garbage).status_code == 401
