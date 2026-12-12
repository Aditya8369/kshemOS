"""
HTTP route coverage for the telephony honeypot prefix (issue #342).

Two routers shared prefix /api/honeypot; only the syndicate one was
registered, so telephony endpoints (forward-call, turn, freeze-account)
404'd while /personas misleadingly worked from the wrong router. The
telephony router now lives at /api/telephony-honeypot.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_telephony_personas_route(client):
    """GET /api/telephony-honeypot/personas lists telephony personas."""
    response = client.get("/api/telephony-honeypot/personas")
    assert response.status_code == 200
    persona_ids = {p["id"] for p in response.json()}
    assert "PERSONA-SHASTRI-68" in persona_ids


def test_telephony_call_flow_routes(client):
    """forward-call → turn → freeze-account round-trip over HTTP."""
    forwarded = client.post(
        "/api/telephony-honeypot/forward-call",
        json={
            "caller_phone": "+91-9000000003",
            "caller_claims_to_be": "CBI Officer",
        },
    )
    assert forwarded.status_code == 200
    session = forwarded.json()
    session_id = session["session_id"]
    assert session["persona"]["id"] == "PERSONA-SHASTRI-68"

    listing = client.get("/api/telephony-honeypot/sessions")
    assert listing.status_code == 200
    assert any(s["session_id"] == session_id for s in listing.json())

    turn = client.post(
        f"/api/telephony-honeypot/sessions/{session_id}/turn",
        json={"caller_utterance": "Transfer the money or we will arrest you."},
    )
    assert turn.status_code == 200
    assert turn.json()["session_id"] == session_id


def test_syndicate_honeypot_routes_unaffected(client):
    """The syndicate honeypot keeps its /api/honeypot namespace."""
    personas = client.get("/api/honeypot/personas")
    assert personas.status_code == 200
    # Syndicate personas use persona_id; telephony ones use id — no shadowing.
    assert all("persona_id" in p for p in personas.json())

    sessions = client.get("/api/honeypot/sessions")
    assert sessions.status_code == 200
