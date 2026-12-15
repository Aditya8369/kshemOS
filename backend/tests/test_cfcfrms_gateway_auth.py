"""
HTTP regression tests for the CFCFRMS gateway auth gate (issue #411).

The gateway-registered outbox/1930 routes (services/cfcfrms_gateway.py)
were reachable unauthenticated, shadowing the gated canonical router.
Drawer-used endpoints now require a principal; replay requires a
supervisor-tier role (mirroring routers/cfcfrms_outbox.py DLQ replay).
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app

SUPERVISOR_TOKEN = "1930-gateway-supervisor-token-0123456789"
OFFICER_TOKEN = "1930-gateway-officer-token-0123456789"


@pytest.fixture(autouse=True)
def auth_env(monkeypatch):
    monkeypatch.setenv(
        "KSHEMOS_ACCESS_TOKENS",
        '{"%s":{"subject":"sup-1930","role":"supervisor","jurisdictions":["*"]},'
        '"%s":{"subject":"off-1930","role":"officer","jurisdictions":["*"]}}'
        % (SUPERVISOR_TOKEN, OFFICER_TOKEN),
    )


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/cfcfrms/outbox"),
        ("POST", "/api/cfcfrms/outbox/NOPE/replay"),
        ("POST", "/api/cfcfrms/outbox/process-retries"),
        ("GET", "/api/v1/1930/queue"),
        ("POST", "/api/v1/1930/sync-liaison-logs"),
        ("POST", "/api/v1/1930/complaints"),
        ("GET", "/api/v1/1930/complaints/ACK-1/poll"),
    ],
)
def test_gateway_endpoints_require_auth(client, method, path):
    """Every drawer-used gateway endpoint rejects unauthenticated calls."""
    response = client.request(method, path, json={} if method == "POST" else None)
    assert response.status_code == 401


def test_replay_requires_supervisor_role(client):
    """Officer-role principals may not replay outbox jobs (403, not 401)."""
    response = client.post(
        "/api/cfcfrms/outbox/NOPE/replay",
        headers={"Authorization": f"Bearer {OFFICER_TOKEN}"},
    )
    assert response.status_code == 403


def test_supervisor_passes_auth_gate(auth_env):
    """Supervisor principal passes the gate (may still fail downstream on DB/job)."""
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(
        "/api/cfcfrms/outbox/NOPE/replay",
        headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"},
    )
    assert response.status_code != 401
    assert response.status_code != 403
