"""
HTTP regression tests for advisory-subscription auth (issue #412).

Subscriber PII previously required only any non-empty X-Officer-Badge
header (the frontend even invented 'BADGE-CMD-701'), and dispatch had
no auth at all. Both now require a verified principal; dispatch is
supervisor-tier.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

OFFICER = "advisory-officer-token-0123456789ab"
SUPERVISOR = "advisory-supervisor-token-01234567"


@pytest.fixture(autouse=True)
def auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"off-412","role":"officer","jurisdictions":["*"]},'
        '"%s":{"subject":"sup-412","role":"supervisor","jurisdictions":["*"]}}'
        % (OFFICER, SUPERVISOR),
    )


@pytest.fixture
def client():
    return TestClient(app)


def test_subscribers_require_auth(client):
    """Fake badge headers no longer unlock the subscriber directory."""
    fake = client.get(
        "/api/advisory-subscriptions/subscribers",
        headers={"X-Officer-Badge": "BADGE-CMD-701"},
    )
    assert fake.status_code == 401

    anon = client.get("/api/advisory-subscriptions/subscribers")
    assert anon.status_code == 401


def test_subscribers_with_officer_bearer(client):
    """A verified officer principal can list subscribers."""
    response = client.get(
        "/api/advisory-subscriptions/subscribers",
        headers={"Authorization": f"Bearer {OFFICER}"},
    )
    assert response.status_code == 200


def test_dispatch_requires_supervisor(client):
    """Dispatch: unauthenticated → 401, officer → 403, supervisor passes gate."""
    anon = client.post("/api/advisory-subscriptions/dispatch/ADV-NOPE")
    assert anon.status_code == 401

    officer = client.post(
        "/api/advisory-subscriptions/dispatch/ADV-NOPE",
        headers={"Authorization": f"Bearer {OFFICER}"},
    )
    assert officer.status_code == 403

    supervisor = client.post(
        "/api/advisory-subscriptions/dispatch/ADV-NOPE",
        headers={"Authorization": f"Bearer {SUPERVISOR}"},
    )
    assert supervisor.status_code == 404  # passed gate; advisory unknown
